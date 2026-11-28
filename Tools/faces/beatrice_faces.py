#!/usr/bin/env python3
"""
Beatrice - face finder.

Generates casting-style headshots for the major characters against an Azure AI
Foundry image deployment (gpt-image-2 or FLUX), one image per face line, and
saves them into a folder per character.

SETUP (once)
    pip install --upgrade openai azure-identity

    Set these environment variables (values from your Foundry deployment page):
        AZURE_OPENAI_ENDPOINT    e.g. https://my-resource.services.ai.azure.com
        AZURE_IMAGE_DEPLOYMENT   your deployment name, e.g. gpt-image-2
        AZURE_OPENAI_API_KEY     the key (leave unset to sign in with Entra ID
                                 via `az login` instead)
    Optional:
        AZURE_OPENAI_API_VERSION only for the older dated API; leave unset

RUN
    python beatrice_faces.py --list               # show the character names
    python beatrice_faces.py                      # EVERY character, 12 faces each
    python beatrice_faces.py beatrice             # one character
    python beatrice_faces.py mary pearl adelaide  # several
    python beatrice_faces.py durand --faces 1 4 7 # only some faces
    python beatrice_faces.py mavious --takes 2    # two takes of every face
    python beatrice_faces.py --dry-run            # print the prompts, call nothing

Images land in <repo>/Proposed/faces/<character>/<character>_<face>_<take>.png
(local only, not committed), with a
prompts.txt beside them so you know which line made which face.
"""

import argparse
import base64
import concurrent.futures as cf
import os
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_OUT = REPO / "Proposed" / "faces"

# ---------------------------------------------------------------------------
# CHARACTERS - edit the prompts here. [FACE] is replaced by each face line.
# (Midjourney flags such as --chaos don't apply here; the "--no" list becomes
#  the AVOID line instead.)
# ---------------------------------------------------------------------------

HEAD = ("Front-facing head-and-shoulders portrait, looking directly into the "
        "camera lens, face centred and square to the camera.")
TAIL = ("Soft flattering light, plain dark background. Shot on 35mm film, sharp "
        "focus on the eyes. Like a casting photograph for a period drama.")
GHOST_FACE = (
    "Her skin is glazed antique china, like a Victorian porcelain doll come to "
    "life: smooth, hard, high-gloss glaze with sharp specular highlights from the "
    "light; fine hairline crazing at the temples, forehead and neck; rosy blush "
    "and lips painted on over the glaze in fine brushstrokes; finely painted "
    "eyebrows and lashes; large luminous green glass eyes with the depth of "
    "paperweight glass, slightly inset. Beneath the porcelain, a grown woman's "
    "face with mature adult bone structure, expressive and alive."
)
GHOST_TAIL = ("Soft moody light, plain dark background. Shot on 35mm film, sharp "
              "focus on the eyes. A character portrait for a period fantasy film, "
              "eerie and beautiful, not horror.")
GHOST_AVOID = "horror, gore, blood, mask, cat ears, profile, looking away"
EDWARDIAN_AVOID = "modern makeup, modern hairstyle, modern clothing, profile, looking away"

CHARACTERS = {
    "beatrice": {
        "base": (
            "Front-facing head-and-shoulders portrait, looking directly into the "
            "camera lens, face centred and square to the camera. London 1905, the "
            "most celebrated dressmaker in London, mid-forties. A handsome, striking "
            "woman rather than a pretty one: strong elegant bone structure, defined "
            "jaw, long neck, regal poised bearing, cool self-possession. [FACE]. "
            "Impeccably groomed, hair swept into a sleek polished Edwardian chignon. "
            "Crisp, perfectly pressed ivory silk blouse with a tall boned lace collar "
            "and a jet brooch at the throat. Soft flattering light, plain dark "
            "background. Shot on 35mm film, sharp focus on the eyes. Like a casting "
            "photograph for a period drama lead."
        ),
        "avoid": "wrinkled fabric, messy hair, haggard, tired, profile, looking away",
        "faces": [
            "Long narrow face, high cheekbones, hooded grey eyes, thin lips, ash-blonde hair",
            "Square jaw, strong Roman nose, heavy dark brows, olive skin, black hair",
            "Heart-shaped face, wide-set pale blue eyes, freckles, auburn hair",
            "Deep brown skin, broad cheekbones, full lips, steady dark eyes, close-set brows",
            "Sharp angular features, deep-set eyes, prominent collarbones, greying brown hair",
            "Round soft face, small mouth, deceptively gentle eyes, chestnut hair",
            "Pale and severe, aquiline nose, thin arched brows, very light grey eyes, silver-streaked hair",
            "Warm brown skin, oval face, heavy-lidded eyes, strong straight nose, dark hair",
            "Broad forehead, wide mouth, strong nose, intelligent green eyes, light brown hair",
            "Delicate features grown firm with age, faint lines, composed mouth, honey-blonde hair",
            "East Asian features, high forehead, calm unreadable eyes, jet-black hair",
            "Pronounced cheekbones, hooded hazel eyes, iron-grey hair",
        ],
    },
    "durand": {
        "base": (
            "Front-facing head-and-shoulders portrait, looking directly into the "
            "camera lens, face centred and square to the camera. London 1905, the "
            "head of an old, distinguished London tailoring house, late forties. "
            "Strikingly handsome, a matinee idol in his prime: chiselled jaw, strong "
            "straight nose, clear magnetic eyes, a full head of hair, the kind of man "
            "a room turns to look at. An easy, practised half-smile that doesn't "
            "quite reach his eyes. [FACE]. Impeccably barbered. Flawless bespoke "
            "Savile Row tailoring: charcoal morning coat, dove-grey silk waistcoat, "
            "high starched wing collar, silk cravat with a pearl pin, gold watch "
            "chain. Soft flattering light, plain dark background. Shot on 35mm film, "
            "sharp focus on the eyes. Like a casting photograph for a period drama lead."
        ),
        "avoid": "wrinkled fabric, messy hair, haggard, profile, looking away",
        "faces": [
            "Lean face, sharp cheekbones, grey eyes, dark hair silvering at the temples, clean-shaven",
            "Broad square jaw, warm brown eyes, thick dark hair, neat moustache",
            "Long aristocratic face, aquiline nose, pale blue eyes, sandy-grey hair",
            "Deep brown skin, strong brow, close-cropped beard, steady dark eyes",
            "Fine-boned and boyish, laughter lines, hazel eyes, chestnut hair",
            "Heavy-lidded dark eyes, olive skin, black hair swept back, trimmed beard",
            "Tanned, chiselled features, piercing green eyes, thick salt-and-pepper hair",
            "Classic symmetrical face, deep blue eyes, dark wavy hair, neat moustache",
            "Elegant hollow cheeks, deep-set intense eyes, swept-back iron-grey hair",
            "Wide mouth, dimpled chin, bright brown eyes, auburn hair",
            "Severe straight brows, thin lips, cool grey eyes, sleek black hair",
            "Warm tawny skin, high cheekbones, amber eyes, close-trimmed greying beard",
        ],
    },
    "mavious": {
        "base": (
            "Front-facing head-and-shoulders portrait, looking directly into the "
            "camera lens, face centred and square to the camera. London 1887, a "
            "brilliant young dressmaker in her mid-twenties. Extraordinarily "
            "beautiful, luminous and alive, warm mischievous eyes, the hint of a "
            "laugh about to break, magnetic. [FACE]. Hair in a high knot with a "
            "short curled fringe across the forehead, authentic 1880s style. A "
            "tight-fitting cuirass bodice of rich jewel-coloured silk, small high "
            "standing collar, narrow fitted sleeves, a row of tiny covered buttons, "
            "a cameo at the throat. Soft flattering light, plain dark background. "
            "Shot on 35mm film, sharp focus on the eyes. Like a casting photograph "
            "for a period drama lead."
        ),
        "avoid": (
            "pompadour, puffed sleeves, Gibson girl, 1900s styling, modern makeup, "
            "profile, looking away"
        ),
        "faces": [
            "Heart-shaped face, wide green eyes, dark auburn hair, porcelain skin",
            "Oval face, deep brown eyes, glossy black hair, olive skin",
            "Fine high cheekbones, grey-blue eyes, honey-blonde hair, a few freckles",
            "Deep brown skin, full lips, bright dark eyes, black hair",
            "Delicate features, violet-blue eyes, chestnut hair, rosy complexion",
            "Strong brows, hazel eyes, rich brown hair, a wide generous smile",
            "Warm golden-brown skin, almond eyes, dark wavy hair",
            "Pale and ethereal, light grey eyes, strawberry-blonde hair",
            "Sculpted jaw, amber eyes, copper-red hair",
            "Soft round face, dimples, sparkling blue eyes, dark blonde hair",
            "Striking dark eyes, arched brows, raven hair, ivory skin",
            "Wide-set eyes, sweet pointed chin, light brown hair, sun-kissed skin",
        ],
    },
    "mary": {
        "base": (
            f"{HEAD} London 1908, a teenage apprentice dressmaker from a poor "
            "Italian family in Clerkenwell, a gifted self-taught designer. Fierce "
            "intelligence, quiet determination, the look of someone who will not be "
            "overlooked. [FACE]. Hair pinned up simply, a few loose strands. A "
            "modest, high-necked, worn and much-mended wool dress, a thick knitted "
            f"shawl wrapped round her shoulders, a sprig of holly at her collar. {TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Oval face, dark curly hair, warm olive skin, bright black eyes",
            "Thin face, sharp cheekbones, chestnut hair, hazel eyes",
            "Long face, strong cheekbones, dark brown hair, steady brown eyes",
            "Narrow face, strong dark brows, black hair, olive skin, serious grey eyes",
            "Heart-shaped face, auburn hair, pale skin, green eyes",
            "Wide mouth, dark wavy hair, amber eyes",
            "Angular jaw, mousy brown hair, serious blue-grey eyes",
            "Strong nose, black hair, golden-brown skin, dark eyes",
            "Defined features, light brown hair, olive skin, intense brown eyes",
            "Angular face, very dark eyes, inky black hair, pale olive skin",
            "Deep brown skin, black hair, bright watchful eyes",
            "Dimpled cheeks, dark honey-brown hair, hazel-green eyes",
        ],
    },
    "pearl": {
        "base": (
            f"{HEAD} London 1908, a wealthy, elegant married woman in her late "
            "forties, a committed suffragist. Beautiful, warm, quick-witted, "
            "gracious society manners with steel underneath. She has pale "
            "grey-blue eyes and light honey-brown hair like her younger sister, "
            "but her own distinctly different face: [FACE]. Hair in a soft, full "
            "Edwardian pompadour. A rich lace-trimmed silk blouse of the finest "
            "quality, a small bow of plain red, white and green ribbon at her high "
            f"collar with no badge and no lettering, pearl earrings. {TAIL}"
        ),
        "avoid": "text, lettering, badges, " + EDWARDIAN_AVOID,
        "faces": [
            "a round, soft face with full cheeks, a short nose and a wide warm smile",
            "a heart-shaped face, a small upturned nose, dimples, a rosebud mouth",
            "a broad face, strong cheekbones, a generous mouth, laughter lines",
            "a square face, a straight short nose, full lips, an open friendly look",
            "an oval face, a gently rounded chin, a soft jaw, a sweet curved mouth",
            "a wide face, a button nose, apple cheeks, a merry expression",
            "a full face, a strong dimpled chin, heavy-lidded smiling eyes",
            "a pretty, rounded face, freckles, a small mouth with a full lower lip",
            "a broad brow, wide-set eyes, a short chin, a warm open smile",
            "a soft square jaw, a slightly snub nose, plump cheeks, an easy charm",
            "a heart-shaped face, high round cheeks, a wide mouth, an amused look",
            "a full oval face, a gentle double chin, kind crinkled eyes",
        ],
    },
    "young-pearl": {
        "base": (
            f"{HEAD} London 1883, a pretty, ambitious young woman of twenty-two "
            "who hopes to marry well; elder sister of a gifted young dressmaker. "
            "Smooth young skin, no lines, no grey. She has pale grey-blue eyes and "
            "light honey-brown hair like her younger sister, but her own "
            "distinctly different face: [FACE]. Hair in a high knot with a short "
            "curled fringe, authentic 1880s style. A fitted cuirass bodice in pale "
            "silk trimmed with Chantilly lace, a small high collar, narrow fitted "
            f"sleeves. {TAIL}"
        ),
        "avoid": "puffed sleeves, pompadour, text, " + EDWARDIAN_AVOID,
        "faces": [
            "a round, soft face with full cheeks, a short nose and a wide warm smile",
            "a heart-shaped face, a small upturned nose, dimples, a rosebud mouth",
            "a broad face, strong cheekbones, a generous mouth",
            "a square face, a straight short nose, full lips, an open friendly look",
            "an oval face, a gently rounded chin, a soft jaw, a sweet curved mouth",
            "a wide face, a button nose, apple cheeks, a merry expression",
            "a full face, a dimpled chin, heavy-lidded smiling eyes",
            "a pretty, rounded face, freckles, a small mouth with a full lower lip",
            "a broad brow, wide-set eyes, a short chin, a warm open smile",
            "a soft square jaw, a slightly snub nose, plump cheeks, an easy charm",
            "a heart-shaped face, high round cheeks, a wide mouth, an amused look",
            "a full oval face, a pointed chin, bright laughing eyes",
        ],
    },
    "adelaide": {
        "base": (
            f"{HEAD} London 1908, the forewoman and bookkeeper of a court "
            "dressmaker's, fifty-one years old. Dignified, precise, unflappable, "
            "loyal; kind eyes that miss nothing. [FACE]. Hair in a neat practical "
            "bun. A plain high-collared black wool dress, a small watch pinned at "
            f"her bodice, pince-nez on a fine chain. {TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Long face, grey eyes, greying brown hair",
            "Round kindly face, rosy cheeks, blue eyes, white-streaked hair",
            "Sharp features, thin lips, dark eyes, iron-grey hair",
            "Deep brown skin, warm dark eyes, greying black hair",
            "Square face, hazel eyes, faded auburn hair",
            "Narrow face, pale skin, watery blue eyes, silver hair",
            "Olive skin, heavy-lidded brown eyes, salt-and-pepper hair",
            "Broad face, freckles, green eyes, sandy-grey hair",
            "Fine lines, high forehead, light grey eyes, ash-blonde hair",
            "Strong nose, steady brown eyes, dark hair just greying",
            "Soft jaw, gentle hazel eyes, mousy grey hair",
            "Warm brown skin, high cheekbones, wise dark eyes, grey hair",
        ],
    },
    "carrie": {
        "base": (
            f"{HEAD} London 1908, a nineteen-year-old shopgirl at a fashionable "
            "dressmaker's, from a poor Italian family in Clerkenwell. Proud, "
            "practical, sharp-tongued, chin up, tightly corseted for work. [FACE]. "
            "Hair neatly pinned up with a light-blue bow. A smart black fitted shop "
            f"jacket over a crisp white blouse. {TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Oval face, dark curly hair, olive skin, black eyes",
            "Strong jaw, chestnut hair, sharp brown eyes",
            "Round face, freckles, dark brown hair, hazel eyes",
            "Narrow face, high cheekbones, black hair, grey eyes",
            "Wide mouth, auburn hair, pale skin, green eyes",
            "Golden-brown skin, dark wavy hair, amber eyes",
            "Pointed chin, mousy hair, blue eyes",
            "Strong brows, black hair, deep brown eyes",
            "Deep brown skin, black hair, bright dark eyes",
            "Soft features, light brown hair, brown eyes",
            "Angular face, very dark hair, pale olive skin",
            "Heart-shaped face, dark honey hair, hazel eyes",
        ],
    },
    "tristanna": {
        "base": (
            f"{HEAD} London 1908, a widowed young mother in her mid-twenties from "
            "an Italian family in Clerkenwell, a shopgirl at a dressmaker's. Warm, "
            "tired, funny, resilient. [FACE]. Hair pinned up with a light-blue bow, "
            "a little untidy. A black shop jacket and white apron. "
            f"{TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Round face, dark curly hair, olive skin, warm brown eyes",
            "Thin face, shadows under the eyes, chestnut hair, hazel eyes",
            "Broad smile, black hair, golden-brown skin, dark eyes",
            "Freckled, auburn hair, green eyes",
            "Strong nose, dark wavy hair, amber eyes",
            "Soft features, light brown hair, blue eyes",
            "Deep brown skin, black hair, kind dark eyes",
            "Heart-shaped face, dark brown hair, grey eyes",
            "High cheekbones, black hair, olive skin, tired bright eyes",
            "Dimples, honey-brown hair, brown eyes",
            "Square jaw, mousy hair, steady blue-grey eyes",
            "Wide-set dark eyes, inky black hair, pale olive skin",
        ],
    },
    "elizabeth": {
        "base": (
            f"{HEAD} London 1908, an eighteen-year-old shopgirl and militant "
            "suffragette. Fiery, defiant, fearless. [FACE]. Hair pinned up with a "
            "light-blue bow. A black shop jacket with a purple, white and green "
            f"sash across her chest reading DEEDS NOT WORDS. {TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Sharp features, copper-red hair, freckles, blue eyes",
            "Oval face, dark brown hair, intense brown eyes",
            "Strong jaw, blonde hair, grey eyes",
            "Deep brown skin, black hair, blazing dark eyes",
            "Narrow face, black hair, pale skin, green eyes",
            "Round face, chestnut hair, hazel eyes",
            "High cheekbones, ash-blonde hair, ice-blue eyes",
            "Olive skin, dark curly hair, amber eyes",
            "Pointed chin, mousy hair, fierce grey eyes",
            "Heavy brows, dark hair, brown eyes",
            "Golden-brown skin, dark wavy hair, bright eyes",
            "Wide mouth, auburn hair, sea-green eyes",
        ],
    },
    "lady-cranmoor": {
        "base": (
            f"{HEAD} London 1908, a glamorous countess in her mid-thirties, the "
            "most fashionable woman in society. Confident, worldly, amused, used "
            "to being looked at. [FACE]. Hair in a luxurious Edwardian pompadour "
            "with a jewelled aigrette. A silk gown with a fashionably daring "
            f"neckline and a diamond collar necklace. {TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Heart-shaped face, violet-blue eyes, dark auburn hair",
            "High cheekbones, green eyes, honey-blonde hair",
            "Oval face, dark eyes, glossy black hair, ivory skin",
            "Strong brows, hazel eyes, chestnut hair",
            "Deep brown skin, full lips, sparkling dark eyes, black hair",
            "Fine features, grey eyes, platinum-blonde hair",
            "Olive skin, almond eyes, dark wavy hair",
            "Wide sensual mouth, amber eyes, copper hair",
            "Delicate face, pale blue eyes, strawberry-blonde hair",
            "Sculpted jaw, brown eyes, dark brown hair",
            "Warm golden-brown skin, dark eyes, raven hair",
            "Round face, dimples, blue eyes, golden hair",
        ],
    },
    "earl-of-cranmoor": {
        "base": (
            f"{HEAD} London 1908, an imperious aristocrat in his late fifties, a "
            "leader of a royal trade society. Cold, entitled, dangerous under "
            "perfect manners. [FACE]. Black frock coat, starched wing collar, "
            f"black silk cravat, a gold signet ring. {TAIL}"
        ),
        "avoid": EDWARDIAN_AVOID,
        "faces": [
            "Heavy jowls, pale eyes, grey mutton-chop whiskers",
            "Hawk nose, thin lips, cold grey eyes, white hair",
            "Florid face, bristling grey moustache, small blue eyes",
            "Gaunt face, deep-set dark eyes, slicked silver hair",
            "Square jaw, close-trimmed white beard, steel-grey eyes",
            "Broad face, heavy brows, brown eyes, balding",
            "Long narrow face, drooping eyelids, sandy-grey hair",
            "Weathered face, waxed moustache, hazel eyes",
            "Round face, ruddy cheeks, pale blue eyes, grey hair",
            "Sharp cheekbones, black eyes, dyed black hair",
            "Fleshy lips, hooded eyes, thick white hair",
            "Thin and ascetic, rimless spectacles, iron-grey hair",
        ],
    },
    "mrs-rogers": {
        "base": (
            f"{HEAD} A mysterious, timeless woman of about sixty, the brisk "
            "supervisor of three ghosts. Unsentimental, dry, quietly formidable, "
            "eyes that have seen centuries. [FACE]. Hair in a severe plain bun. A "
            f"plain dark high-collared dress of no particular decade. {TAIL}"
        ),
        "avoid": "modern makeup, " + GHOST_AVOID,
        "faces": [
            "Long face, piercing grey eyes, white hair",
            "Round face, shrewd brown eyes, iron-grey hair",
            "Deep brown skin, sharp dark eyes, grey hair",
            "Angular face, pale blue eyes, silver hair",
            "Broad face, heavy-lidded hazel eyes, salt-and-pepper hair",
            "Olive skin, black eyes, white streak in dark hair",
            "Thin lips, hooked nose, steel-grey eyes",
            "Soft features, unreadable green eyes, ash-grey hair",
            "Golden-brown skin, wise amber eyes, grey hair",
            "Square jaw, cool blue eyes, faded red hair",
            "Fine-boned, very pale, light grey eyes, snow-white hair",
            "Strong brows, dark brown eyes, grey hair",
        ],
    },
    "patsy": {
        "base": (
            f"{HEAD} Patsy, the Ghost of Fashion Past: a wry, warm, mischievous "
            f"woman of about fifty-five who calls everyone 'dearie'. {GHOST_FACE} "
            "[FACE]. Dressed for London 1908: a plum silk walking suit, high lace "
            f"collar, hair swept up. {GHOST_TAIL}"
        ),
        "avoid": GHOST_AVOID,
        "faces": [
            "Ivory porcelain, round face, amused smile, auburn hair",
            "Bone-white porcelain, long face, arched brows, grey hair",
            "Warm bisque porcelain, heart-shaped face, chestnut hair",
            "Deep brown glazed porcelain, broad cheekbones, black hair",
            "Blue-white porcelain, sharp features, silver hair",
            "Honey-glazed porcelain, soft jaw, dark brown hair",
            "Pale pink-blushed porcelain, dimples, strawberry-blonde hair",
            "Celadon-tinted porcelain, high forehead, ash-blonde hair",
            "Cream porcelain, wide mouth, salt-and-pepper hair",
            "Golden-brown glazed porcelain, oval face, dark wavy hair",
            "Chalk-white porcelain, pointed chin, copper hair",
            "Rich umber glazed porcelain, strong brows, grey-streaked black hair",
        ],
    },
    "percella": {
        "base": (
            f"{HEAD} Percella, the Ghost of Fashion Present: a grand, vain, "
            "commanding woman of about fifty-five, utterly delighted with herself. "
            f"{GHOST_FACE} [FACE]. Dressed for London 1908: a magnificent red silk "
            f"gown, hair dressed high with a jewelled comb. {GHOST_TAIL}"
        ),
        "avoid": GHOST_AVOID,
        "faces": [
            "Deep brown glazed porcelain, regal cheekbones, black hair",
            "Ivory porcelain, aquiline nose, raven hair",
            "Golden-brown glazed porcelain, full lips, dark curls",
            "Bone-white porcelain, long elegant face, silver hair",
            "Rich umber porcelain, wide-set eyes, close-cropped grey hair",
            "Warm bisque porcelain, strong jaw, chestnut hair",
            "Honey-glazed porcelain, almond eyes, dark wavy hair",
            "Blue-white porcelain, sharp cheekbones, platinum hair",
            "Mahogany glazed porcelain, broad nose, salt-and-pepper hair",
            "Cream porcelain, heavy-lidded eyes, auburn hair",
            "Deep espresso glazed porcelain, high forehead, sleek black hair",
            "Celadon-tinted porcelain, oval face, iron-grey hair",
        ],
    },
    "felicity": {
        "base": (
            f"{HEAD} Felicity, the Ghost of Fashion Future: a bright, curious, "
            "playful young woman in her twenties, thrilled by everything new. "
            f"{GHOST_FACE} [FACE]. Dressed for London 1908 with a daring modern "
            f"touch: a pale gold silk blouse, hair loosely swept up. {GHOST_TAIL}"
        ),
        "avoid": GHOST_AVOID,
        "faces": [
            "Ivory porcelain, heart-shaped face, dark bobbed curls",
            "Warm bisque porcelain, round face, freckles painted on, red hair",
            "Golden-brown glazed porcelain, dimples, black hair",
            "Pale pink-blushed porcelain, pointed chin, blonde hair",
            "Deep brown glazed porcelain, wide smile, dark curls",
            "Honey-glazed porcelain, almond eyes, glossy black hair",
            "Bone-white porcelain, button nose, chestnut hair",
            "Blue-white porcelain, sharp cheekbones, platinum hair",
            "Cream porcelain, wide-set eyes, light brown hair",
            "Celadon-tinted porcelain, delicate face, auburn hair",
            "Rich umber glazed porcelain, oval face, dark wavy hair",
            "Chalk-white porcelain, impish grin, strawberry-blonde hair",
        ],
    },
}

# ---------------------------------------------------------------------------


def build_prompt(char: dict, face: str) -> str:
    prompt = char["base"].replace("[FACE]", face)
    if char.get("avoid"):
        prompt += f" Avoid: {char['avoid']}."
    return prompt


def make_client():
    try:
        from openai import AzureOpenAI, OpenAI
    except ImportError:
        sys.exit("Missing package. Run: pip install --upgrade openai azure-identity")

    raw = os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip()
    if not raw:
        sys.exit("Set AZURE_OPENAI_ENDPOINT (from your Foundry deployment page).")
    # Keep only https://host - drops /openai/..., /api/projects/..., ?api-version=...
    from urllib.parse import urlparse
    parsed = urlparse(raw if "://" in raw else "https://" + raw)
    endpoint = f"https://{parsed.netloc}"

    key = os.environ.get("AZURE_OPENAI_API_KEY")
    api_version = os.environ.get("AZURE_OPENAI_API_VERSION")

    token = None
    if not key:
        # No key: sign in with Entra ID (run `az login` first).
        try:
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        except ImportError:
            sys.exit("No API key set and azure-identity missing. Run: pip install azure-identity")
        scope = ("https://ai.azure.com/.default" if "services.ai.azure.com" in endpoint
                 else "https://cognitiveservices.azure.com/.default")
        token = get_bearer_token_provider(DefaultAzureCredential(), scope)

    print(f"Endpoint: {endpoint}")
    if api_version:
        # Older dated-version API, only if you set AZURE_OPENAI_API_VERSION.
        print(f"API: dated version {api_version}")
        if key:
            return AzureOpenAI(azure_endpoint=endpoint, api_key=key, api_version=api_version)
        return AzureOpenAI(azure_endpoint=endpoint, azure_ad_token_provider=token,
                           api_version=api_version)

    # Default: the Azure OpenAI v1 API - no api-version needed, works with new models.
    print("API: v1")
    return OpenAI(base_url=f"{endpoint}/openai/v1/", api_key=key or token)


class SetupError(Exception):
    """Wrong endpoint, deployment name or key - no point retrying."""

    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


SETUP_HELP = {
    401: "Key rejected. Re-copy AZURE_OPENAI_API_KEY from the deployment page.",
    403: "Access denied. Your account or key lacks rights on this resource.",
    404: ("Not found. Check that AZURE_IMAGE_DEPLOYMENT is the deployment NAME exactly "
          "as shown in Foundry (case matters), and that the endpoint is the resource "
          "that deployment lives in."),
}


def generate_one(client, deployment, prompt, out_path, size, quality, retries=4):
    for attempt in range(1, retries + 1):
        try:
            kwargs = {"model": deployment, "prompt": prompt, "size": size, "n": 1}
            if quality:
                kwargs["quality"] = quality
            result = client.images.generate(**kwargs)
            image = result.data[0]
            if getattr(image, "b64_json", None):
                out_path.write_bytes(base64.b64decode(image.b64_json))
            elif getattr(image, "url", None):
                with urllib.request.urlopen(image.url) as resp:
                    out_path.write_bytes(resp.read())
            else:
                raise RuntimeError("No image returned")
            return f"saved  {out_path}"
        except Exception as exc:  # rate limits, timeouts, content filter
            msg = str(exc)
            status = getattr(exc, "status_code", None)
            if status in (401, 403, 404):
                raise SetupError(status, msg) from exc
            if any(s in msg for s in ("content_policy", "content_filter", "safety system")):
                return f"BLOCKED {out_path.name}: safety filter - no retry"
            if attempt == retries:
                return f"FAILED {out_path.name}: {msg[:200]}"
            time.sleep(10 * attempt)


def main():
    parser = argparse.ArgumentParser(description="Generate casting headshots for Beatrice.")
    parser.add_argument("characters", nargs="*",
                        help="beatrice, durand, mavious (default: all)")
    parser.add_argument("--faces", nargs="+", type=int,
                        help="face numbers to run, e.g. --faces 1 4 7 (default: all 12)")
    parser.add_argument("--takes", type=int, default=1, help="images per face (default 1)")
    parser.add_argument("--size", default="1024x1536", help="default 1024x1536 (portrait)")
    parser.add_argument("--quality", default="high",
                        help="gpt-image-1: low/medium/high. Use --quality '' for FLUX")
    parser.add_argument("--workers", type=int, default=3, help="parallel requests (default 3)")
    parser.add_argument("--out", default=str(DEFAULT_OUT),
                        help="output folder (default <repo>/Proposed/faces)")
    parser.add_argument("--dry-run", action="store_true", help="print prompts only")
    parser.add_argument("--list", action="store_true", help="list character names")
    parser.add_argument("--redo", action="store_true",
                        help="regenerate images that already exist (default: skip them)")
    args = parser.parse_args()

    if args.list:
        for name, char in CHARACTERS.items():
            print(f"{name:18} {len(char['faces'])} faces")
        return

    names = [n.lower() for n in args.characters] or list(CHARACTERS)
    unknown = [n for n in names if n not in CHARACTERS]
    if unknown:
        sys.exit(f"Unknown character(s): {', '.join(unknown)}. Choose from: {', '.join(CHARACTERS)}")

    jobs = []
    for name in names:
        char = CHARACTERS[name]
        folder = Path(args.out) / name
        if not args.dry_run:
            folder.mkdir(parents=True, exist_ok=True)
        log_lines = []
        for i, face in enumerate(char["faces"], start=1):
            if args.faces and i not in args.faces:
                continue
            prompt = build_prompt(char, face)
            log_lines.append(f"{name}_{i:02d}: {face}")
            for take in range(1, args.takes + 1):
                out_path = folder / f"{name}_{i:02d}_{take}.png"
                if out_path.exists() and not args.redo:
                    continue  # already made - skip it
                jobs.append((prompt, out_path))
        if not args.dry_run:
            with open(folder / "prompts.txt", "a", encoding="utf-8") as log:
                log.write("\n".join(log_lines) + "\n")

    if args.dry_run:
        for prompt, out_path in jobs:
            print(f"\n[{out_path}]\n{prompt}")
        print(f"\n{len(jobs)} images would be generated.")
        return

    deployment = os.environ.get("AZURE_IMAGE_DEPLOYMENT")
    if not deployment:
        sys.exit("Set AZURE_IMAGE_DEPLOYMENT to your image deployment name.")
    client = make_client()

    # Test the setup on the first image before launching the rest.
    print(f"Generating {len(jobs)} images with '{deployment}'...")
    if not jobs:
        print("Nothing to do - every image already exists. Use --redo to regenerate.")
        return
    first, rest = jobs[0], jobs[1:]
    try:
        print(generate_one(client, deployment, *first, args.size, args.quality))
    except SetupError as err:
        print(f"\nSTOPPED - error {err.status}. {SETUP_HELP[err.status]}")
        print(f"Details: {str(err)[:300]}")
        sys.exit(1)

    with cf.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(generate_one, client, deployment, p, o, args.size, args.quality)
            for p, o in rest
        ]
        for f in cf.as_completed(futures):
            try:
                print(f.result())
            except SetupError as err:
                print(f"FAILED: error {err.status}. {SETUP_HELP[err.status]}")
    print(f"Done. Look in {Path(args.out).resolve()}")


if __name__ == "__main__":
    main()

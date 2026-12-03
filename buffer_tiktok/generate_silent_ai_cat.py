#!/usr/bin/env python3
"""Generate a NEW original, silent, caption-free moving AI cat per 96-minute TikTok slot.

The AI must create video from a prompt; no stock footage, slideshow, subtitles,
music, speech, on-screen text, branding, or externally supplied images.
User-facing ENGLISH descriptions are separate Buffer/TikTok post captions.
No output is published unless it passes objective video/audio checks.
"""
import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "social_videos"
SLOT_MINUTES = 96
# The TikTok automation began on 16 November around 08:00 UTC (slot 5).
# Old, missed slots stay eligible after midnight; no other user's account is used.
BACKFILL_START_DAY = dt.date(2026, 11, 16)
BACKFILL_START_SLOT = 5
# Visibility recovery: reduce volume while platform distribution is unverified.
# The 15-slot clock remains available for future use; the active recovery
# dates intentionally produce only three UNIQUE original videos per UTC day.
RECOVERY_START_DAY = dt.date(2026, 11, 17)
RECOVERY_SLOTS = (0, 5, 10)  # 00:00, 08:00, 16:00 UTC
# Retain two missed November 20 publication slots after midnight.
RECOVERY_PRIORITY_BACKFILL_DAY = dt.date(2026, 11, 20)
RECOVERY_PRIORITY_BACKFILL_SLOTS = (0, 5)
MIN_STORY_SECONDS = 8.0

# One secular festive episode each day, UTC = Belfast time in December.
# Use one open slot today because the regular 16:00 yoga slot has an artifact.
HOLIDAY_START = dt.date(2026, 12, 3)
HOLIDAY_END = dt.date(2026, 12, 25)
HOLIDAY_SCENES = (
    ("christmas-tree-gift", "ginger tabby with amber eyes", "walks two short steps, sniffs one red gift wrapped with a fixed green ribbon under the lit tree, then looks up", "The gift inspector has arrived. Would you trust those paws?"),
    ("christmas-tree-lights", "black shorthair with round green eyes", "sits at a distance from a tabletop tree and watches its warm lights", "A little holiday wonder in one very serious stare."),
    ("christmas-window-frost", "silver mackerel tabby with gray eyes", "watches snow outside through one frosted window and lifts an ear", "The snow forecast has been approved by the window supervisor."),
    ("christmas-plaid-blanket", "calico shorthair with copper eyes", "kneads one stationary plaid blanket and lowers its chin", "Holiday blanket testing is a full-time job."),
    ("christmas-felt-snowman", "white shorthair with blue eyes", "tilts its head at one large felt snowman ornament resting upright", "A very quiet meeting between two winter experts."),
    ("christmas-wreath", "brown tabby with hazel eyes", "looks up at a simple pine wreath secured to the wall", "The wreath is under professional feline review."),
    ("christmas-gift-bag", "cream Devon Rex with yellow eyes", "sniffs the edge of a plain paper gift bag resting upright", "The gift bag has been inspected. No receipts needed."),
    ("christmas-winter-cushion", "blue-gray shorthair with copper eyes", "rests one paw on a snowflake-pattern cushion and slowly blinks", "A soft landing for the busiest paws of the season."),
    ("christmas-red-stockings", "tuxedo shorthair with yellow-green eyes", "looks up at one red stocking securely hung out of reach", "Apparently the stocking is already spoken for."),
    ("christmas-snow-globe", "seal-point Siamese with blue eyes", "lowers its head to look at one fixed snow globe and watches quietly", "Snow report: one extremely dedicated observer."),
    ("christmas-fir-branch", "cinnamon Abyssinian with gold eyes", "glances toward a single decorative fir branch set behind glass", "A tiny holiday critic with a very thoughtful expression."),
    ("christmas-paper-snowflake", "orange-and-white shorthair with green eyes", "looks at a single white paper snowflake fixed to the window", "The snowflake is being watched very closely."),
    ("christmas-green-present", "dark tortoiseshell with amber eyes", "rests its chin against one flat green gift box", "Someone found the perfect spot for a holiday nap."),
    ("christmas-warm-lantern", "long-haired black cat with yellow eyes", "slowly blinks beside a closed lantern with a steady electric light", "The softest glow and the sleepiest holiday inspector."),
    ("christmas-festive-doormat", "buff tabby with copper eyes", "steps onto one red woven doormat and turns to look back", "Home for the holidays, finally."),
    ("christmas-gingerbread-shape", "lilac Burmese with golden eyes", "tilts its head at a large wooden gingerbread-shaped decoration", "That is not a cookie. Try telling the holiday inspector."),
    ("christmas-gold-bauble", "gray-and-white longhair with green eyes", "watches one large matte gold ornament secured to a stand", "The ornament has passed the stare test."),
    ("christmas-cosy-mitten", "chocolate-brown Burmese with yellow eyes", "puts its nose near a single knitted mitten on the bench", "Winter mittens are now officially cat-approved."),
    ("christmas-wrapping-paper", "lynx-point shorthair with pale blue eyes", "gently rests one paw on a single unrolled sheet of plain gift paper", "Wrapping might take a little longer this year."),
    ("christmas-snowy-window-seat", "red long-haired cat with amber eyes", "settles onto a windowsill and tracks one natural drift of snow outside", "The best seat in the house is taken."),
    ("christmas-velvet-cushion", "black-and-white longhair with green eyes", "stretches its forelegs on one burgundy velvet cushion", "Festive stretch, followed by a well-earned nap."),
    ("christmas-under-the-tree", "pale silver tabby with blue-green eyes", "lies just beside a small decorated tree and looks up at its steady lights", "The best part of the evening is the quiet moment."),
    ("christmas-christmas-morning", "golden shaded shorthair with deep green eyes", "looks up around one plain red gift box and gently flicks its tail", "Happy holidays from the smallest member of the gift team."),
)

# All actions are lighthearted, safe and friendly; none involve a person,
# impersonation, frightening animals, dangerous stunts or politics.
# Slugs, shot directions and captions stay matched in the video metadata.
SCENES = [
    ("baking-pancakes", "carefully flips one small pancake in a frying pan with a tiny spatula, then looks pleased with itself", "The chef has four paws and very high breakfast standards. Who wants pancakes?", "#AICat #CatChef #FunnyCats"),
    ("folding-laundry", "very carefully folds a tiny clean towel on a table, then admires the neat stack", "Laundry day has a new supervisor. Would you hire this little helper?", "#AICat #LaundryDay #FunnyCats"),
    ("watering-plants", "waters a houseplant with a small watering can, then checks a leaf with great seriousness", "The garden department's newest employee takes this job VERY seriously. ", "#AICat #PlantLover #CuteCats"),
    ("knitting-scarf", "knits a bright blue scarf with chunky knitting needles, pauses to inspect the stitches", "Grandma's knitting club just got an unexpected new member. ", "#AICat #CozyVibes #CatTok"),
    ("brushing-teeth", "holds a little toothbrush and gently brushes its own tiny teeth in front of a bathroom mirror", "When the dentist says brush twice a day and you take it personally. ", "#AICat #MorningRoutine #FunnyCats"),
    ("doing-yoga", "does a gentle yoga stretch on a miniature yoga mat, then settles into a proud pose", "The yoga instructor accepts payment in treats. ", "#AICat #CatYoga #Wellness"),
    ("painting-sunset", "paints a colorful abstract sunset with a small paintbrush on a blank canvas, then admires its work", "The art critic is also the artist. Five stars from the paws committee. ", "#AICat #CatArtist #ArtTok"),
    ("vacuuming-rug", "carefully pushes a tiny lightweight vacuum cleaner across a clean living-room rug", "Someone finally volunteered to do the vacuuming. ", "#AICat #CleaningDay #FunnyCats"),
    ("making-tea", "gently pours from a tiny teapot into a cup at a quiet afternoon tea table", "Tea time is serious business for this little host. Milk or no milk?", "#AICat #TeaTime #BritishHumour"),
    ("gardening", "uses a miniature garden trowel to pat fresh soil around a little potted flower", "The new gardener has a very paws-on approach. ", "#AICat #Gardening #CuteCats"),
    ("typing-on-laptop", "pretends to type rapidly on a closed-screen laptop keyboard and then gives the camera a businesslike look", "Very busy. Absolutely no idea what the deadline is. ", "#AICat #OfficeCat #WorkHumor"),
    ("playing-piano", "plays a few piano keys with its two front paws, proudly pausing after its performance", "The tiniest piano recital in town. Standing ovation? ", "#AICat #PianoCat #FunnyCats"),
    ("making-sandwich", "carefully stacks slices of bread and lettuce into a tiny sandwich on a plate", "Lunch is officially in expert paws. Rate this sandwich from 1 to 10.", "#AICat #CatChef #LunchTime"),
    ("making-bed", "pulls a small blanket neatly across a tiny bed and carefully pats the pillow", "The bed-making champion has arrived. ", "#AICat #CozyCat #CuteCats"),
    ("doing-puzzles", "sorts colorful wooden jigsaw pieces on a table and gently fits two pieces together", "A true puzzle genius. We think. ", "#AICat #PuzzleTime #SmartCat"),
    ("making-coffee", "carefully lifts a tiny espresso cup, takes a pretend sip, then gives a sleepy blink", "First coffee, then world domination. Or a nap. ", "#AICat #CoffeeCat #MorningMood"),
    ("wrapping-gifts", "wraps a little present in plain colorful paper and ties an oversized ribbon with its paws", "This present was wrapped with love. And a few paw prints. ", "#AICat #GiftWrapping #CuteCats"),
    ("reading-book", "turns one page of a completely blank picture book with a paw while sitting in a comfy armchair", "Book club meets every day. Everyone falls asleep by chapter two. ", "#AICat #BookTok #CozyVibes"),
    ("rolling-dough", "rolls out cookie dough with a tiny rolling pin on a clean kitchen counter", "Today's baking assistant is kneading a promotion. ", "#AICat #BakingCat #FunnyCats"),
    ("washing-dishes", "gently scrubs a small clean plate using a sponge beside a kitchen sink, without splashing", "Can we all agree this cat deserves a raise? ", "#AICat #KitchenHelper #CatTok"),
    ("taking-selfie", "holds up a tiny camera to take a selfie, then poses with an adorably serious expression", "The influencer has arrived. Zero sponsored treats so far. ", "#AICat #CatInfluencer #FunnyCats"),
    ("building-pillow-fort", "stacks a few colorful couch cushions into a miniature pillow fort and crawls inside", "The architect has approved the new living room. ", "#AICat #PillowFort #CatTok"),
    ("making-flower-bouquet", "carefully arranges a little bunch of colorful artificial flowers inside a vase", "Your flowers have been arranged by a professional. Allegedly. ", "#AICat #FlowerArranging #CuteCats"),
    ("checking-mail", "opens an empty unmarked envelope and peers inside with exaggerated anticipation", "Checking the mail for a letter from the treat company. ", "#AICat #CatLife #FunnyCats"),
    ("organizing-bookshelf", "straightens several blank-spined colorful books on a low shelf, then steps back proudly", "The library is now under new management. ", "#AICat #BookLover #CuteCats"),
    ("making-smoothie", "places pieces of banana in an unplugged clear blender jug and admires the ingredients", "The smoothie bar's newest employee is learning fast. ", "#AICat #KitchenCat #FunnyCats"),
    ("polishing-shoes", "carefully buffs one little clean shoe with a soft cloth on a wooden table", "The attention to detail is impeccable. The shoe is still tiny. ", "#AICat #FunnyCats #CatTok"),
    ("setting-dinner-table", "neatly sets down a little plate and folded napkin on a table, ready for dinner", "Dinner is served. The chef demands treats as a tip. ", "#AICat #DinnerTime #CuteCats"),
    ("decorating-cupcake", "carefully decorates a tiny cupcake with a dab of pink icing, then admires it", "A cupcake designed by an artist with paws. ", "#AICat #CupcakeArt #BakingCat"),
    ("using-telescope", "looks through a tiny toy telescope from a balcony at the peaceful evening sky", "Searching for the planet made entirely of treats. ", "#AICat #Stargazing #FunnyCats"),
    ("ironing-shirt", "carefully smooths a doll-size shirt with an unplugged toy iron and hangs it neatly", "The tiny laundry expert is ironing out life's problems.", "#AICat #LaundryDay #CuteCats"),
    ("pouring-cereal", "pours cereal from a small blank box into a bowl, then gently picks up a spoon", "Breakfast is officially a paw-fessional operation.", "#AICat #BreakfastTime #FunnyCats"),
    ("packing-lunch", "packs a tiny sandwich and apple into a small plain lunchbox", "Lunch packed. Productivity optional.", "#AICat #LunchPrep #CatTok"),
    ("stacking-cups", "carefully stacks colorful empty paper cups into a very tall tower", "Engineering degree: pending. Confidence: unlimited.", "#AICat #CatEngineering #FunnyCats"),
    ("organizing-socks", "sorts several tiny colorful clean socks into matching pairs", "The sock detective has finally cracked the case.", "#AICat #LaundryDay #FunnyCats"),
    ("making-paper-plane", "folds a clean unmarked sheet of paper into a little airplane", "First-class travel, economy-size aircraft.", "#AICat #PaperCrafts #CuteCats"),
    ("folding-paper-boat", "folds a little blue origami boat out of plain paper", "Captain Whiskers is preparing to sail.", "#AICat #Origami #CatTok"),
    ("potting-succulent", "gently places a small succulent into a plain ceramic plant pot", "This gardener has extremely good paws for plants.", "#AICat #PlantTok #CuteCats"),
    ("polishing-glasses", "carefully wipes a pair of small spectacles with a soft cloth", "The professor is ready for another important nap.", "#AICat #ProfessorCat #FunnyCats"),
    ("checking-watch", "peeks at a blank-faced toy wristwatch, then looks dramatically surprised", "Is it snack o'clock yet? Asking for a friend.", "#AICat #SnackTime #FunnyCats"),
    ("building-cardboard-house", "folds up a small plain cardboard box into a cozy miniature house", "Property developer. Budget: one cardboard box.", "#AICat #CardboardHouse #CatTok"),
    ("drawing-abstract-art", "makes joyful colorful abstract squiggles on plain art paper with a crayon, no letters or numbers", "A little modern art from a very serious artist.", "#AICat #ArtTok #CuteCats"),
    ("making-fruit-salad", "carefully arranges precut strawberry and banana pieces in a small bowl", "Today's five-star menu is extremely fruity.", "#AICat #FruitSalad #FunnyCats"),
    ("placing-bookmarks", "slides a colorful blank bookmark between the pages of an open picture book", "Bookmark placed. Time for an intellectual nap.", "#AICat #BookTok #CozyCats"),
    ("watering-window-flowers", "gently waters colorful flowers in a window box with a tiny watering can", "The neighborhood flower inspector is on duty.", "#AICat #FlowerTok #CatLife"),
    ("wiping-window", "cleans a little section of a window with a soft microfiber cloth", "Window cleaning: now available in paws-size.", "#AICat #CleaningDay #FunnyCats"),
    ("sorting-crayons", "arranges wax crayons by their colors into a tidy rainbow", "Color coordination is this cat's superpower.", "#AICat #RainbowArt #CuteCats"),
    ("arranging-cushions", "perfectly lines up three colorful cushions on a sofa and steps back to admire them", "Interior design by a surprisingly picky cat.", "#AICat #InteriorDesign #CatTok"),
    ("dusting-bookshelf", "carefully dusts a low bookshelf with a fluffy little duster", "Someone takes spring cleaning very seriously.", "#AICat #SpringCleaning #FunnyCats"),
    ("painting-wooden-fence", "uses a tiny soft paintbrush to paint a clean decorative wooden fence panel", "That fence has never looked so important.", "#AICat #DIYCat #FunnyCats"),
    ("practicing-tai-chi", "slowly performs a gentle tai chi pose on a small mat", "Inner peace, outer fluff.", "#AICat #MindfulCat #CuteCats"),
    ("photographing-flowers", "holds a small unbranded toy camera and takes pictures of a bunch of flowers", "The photographer requests payment in snacks.", "#AICat #CatPhotographer #FunnyCats"),
    ("packing-suitcase", "carefully packs a folded colorful scarf into a tiny rolling suitcase", "The travel plans are ambitious. The suitcase is not.", "#AICat #TravelCat #FunnyCats"),
    ("rolling-suitcase", "proudly pulls a miniature wheeled suitcase down a tidy hallway", "Going on vacation. Back before dinner.", "#AICat #VacationMode #CatTok"),
    ("reading-blank-newspaper", "carefully unfolds a blank newsprint-style sheet and peers over the top", "Breaking news: the treat supply is running low.", "#AICat #MorningNews #FunnyCats"),
    ("whisking-cake-batter", "gently stirs cake batter in a bowl with a small wooden whisk", "The pastry department has hired a new whisker.", "#AICat #BakingCat #CatTok"),
    ("spreading-jam", "carefully spreads strawberry jam onto a piece of toast using a rounded butter spreader", "Breakfast is toast-ally under control.", "#AICat #BreakfastCat #FunnyCats"),
    ("stirring-hot-chocolate", "gently stirs a cooled cup of pretend hot chocolate with a tiny spoon", "The hot chocolate committee has reached a decision.", "#AICat #CozyTime #CuteCats"),
    ("planting-seedlings", "carefully plants a little leafy seedling in a pot of soft soil", "Tiny plant. Big gardener energy.", "#AICat #Gardening #CatTok"),
    ("sweeping-patio", "sweeps a few dry leaves on a quiet patio with a miniature broom", "The patio maintenance team works for treats.", "#AICat #GardenLife #FunnyCats"),
    ("mopping-floor", "slowly pushes a miniature clean damp mop over a tiled floor", "A surprisingly dedicated member of the cleaning crew.", "#AICat #CleanWithMe #FunnyCats"),
    ("practicing-ballet", "does an elegant little ballet pose beside a wooden dance barre", "The tiniest ballerina has entered the stage.", "#AICat #BalletCat #CuteCats"),
    ("doing-gentle-exercise", "performs one slow easy stretch with paws on a soft exercise mat", "Personal trainer available. Payment by treats only.", "#AICat #FitCat #CatTok"),
    ("lifting-toy-weights", "lifts two extremely lightweight foam toy dumbbells in a playful workout", "Gym membership: one nap and two snacks.", "#AICat #GymCat #FunnyCats"),
    ("polishing-trophy", "gently buffs a small blank golden trophy with a soft cloth", "Award winner. Category: excellent napping.", "#AICat #AwardWinning #FunnyCats"),
    ("planting-tulip", "plants one colorful tulip into a little flower pot", "The tulip has a new very fluffy landlord.", "#AICat #FlowerGarden #CuteCats"),
    ("sorting-buttons", "sorts several oversized colorful craft buttons into neat color groups", "Spreadsheet skills, but make them adorable.", "#AICat #OrganizedCat #FunnyCats"),
    ("sewing-fabric-patch", "carefully arranges a soft fabric patch onto a little cloth using a safe plastic sewing tool", "Fashion designer with impeccable whiskers.", "#AICat #CraftTok #CatLife"),
    ("knitting-hat", "works on a tiny colorful knitted hat with extra chunky soft needles", "Winter fashion is looking pawsome.", "#AICat #KnittingCat #CozyCats"),
    ("painting-plant-pot", "paints cheerful abstract color stripes on a plain flower pot", "The pottery collection just got a makeover.", "#AICat #DIYDecor #ArtCat"),
    ("decorating-blank-card", "decorates a blank greeting card with colorful shapes and no written words", "Someone is sending handmade happiness today.", "#AICat #CraftTime #CuteCats"),
    ("stamping-shapes", "presses a round foam stamp into washable paint and makes colorful shapes on paper", "Print shop open. No receipts, only purrs.", "#AICat #CreativeCat #ArtTok"),
    ("setting-picnic-blanket", "carefully unfolds a small gingham picnic blanket on a grassy garden lawn", "The picnic organiser has arrived early.", "#AICat #PicnicTime #CuteCats"),
    ("serving-cupcakes", "carefully arranges a few miniature cupcakes on a plain serving tray", "The dessert waiter has excellent taste.", "#AICat #CupcakeTime #FunnyCats"),
    ("balancing-tray", "slowly walks with a small empty tray balanced between its front paws", "Service with a smile and four little paws.", "#AICat #WaiterCat #FunnyCats"),
    ("spinning-globe", "gently spins a colorful unlabeled toy globe and points one paw toward it", "World travel begins right after lunch.", "#AICat #TravelDreams #CatTok"),
    ("magic-flower-trick", "pulls a paper flower from a small empty top hat during a playful magic trick", "A round of applause for the great Meowdini.", "#AICat #MagicCat #FunnyCats"),
    ("playing-chess", "carefully moves one oversized chess piece across a blank-sided chessboard", "Grandmaster of the snack break.", "#AICat #ChessCat #CuteCats"),
    ("stacking-wooden-blocks", "carefully builds a wobbly tower of colorful wooden blocks", "The structural engineer approves this tower.", "#AICat #BuildingBlocks #FunnyCats"),
    ("trying-rain-boots", "tries on a pair of comically oversized colorful toy rain boots", "Ready for puddles. Not ready for the forecast.", "#AICat #RainyDay #CuteCats"),
    ("opening-tiny-umbrella", "opens a little decorative umbrella while standing on a cozy indoor rug", "Prepared for any weather. Even indoors.", "#AICat #UmbrellaCat #FunnyCats"),
    ("sculpting-clay-vase", "shapes a small soft lump of modeling clay into a tiny vase", "An artist at work. Please admire the vase.", "#AICat #ClayArt #CuteCats"),
    ("folding-origami-star", "carefully folds a colorful paper star from a plain square sheet", "This star is officially the cutest in the galaxy.", "#AICat #OrigamiArt #CatTok"),
    ("tying-ribbon", "gently ties a colorful ribbon around a plain flower pot", "A simple ribbon. A major decorating achievement.", "#AICat #CraftyCat #CuteCats"),
    ("sorting-recycling", "sorts clean paper and plastic containers into two plain colored bins", "The recycling manager works for extra treats.", "#AICat #EcoCat #FunnyCats"),
    ("pushing-shopping-trolley", "gently pushes a miniature empty toy shopping trolley past an indoor produce display", "Grocery list: snacks, snacks and more snacks.", "#AICat #ShoppingCat #CatTok"),
    ("arranging-fruit-stand", "places shiny toy fruit into neat rows on a tiny market stall", "Fresh produce and the friendliest shopkeeper.", "#AICat #MarketCat #CuteCats"),
    ("sorting-wooden-coins", "carefully arranges oversized plain wooden pretend coins into tiny stacks", "The accountant says the snack budget is approved.", "#AICat #MoneyCat #FunnyCats"),
    ("playing-xylophone", "gently taps oversized colorful keys of a toy xylophone with a soft foam mallet", "A silent concert for the world's fluffiest audience.", "#AICat #MusicCat #CuteCats"),
    ("washing-mirror", "gently wipes a small mirror with a soft cloth and admires its reflection", "Mirror, mirror, who's the fluffiest of all?", "#AICat #MirrorCat #FunnyCats"),
    ("hanging-laundry", "clips two tiny clean socks onto a low indoor miniature clothesline", "The laundry service is now open for business.", "#AICat #LaundryCat #CuteCats"),
    ("watering-herbs", "gently waters two pots of fresh kitchen herbs on a window ledge", "A budding chef and now a herb gardener.", "#AICat #HerbGarden #CatTok"),
    ("cleaning-toy-car", "carefully polishes a tiny parked toy car with a soft cloth", "Car wash open. Five-star paw service.", "#AICat #CarWash #FunnyCats"),
    ("teaching-teddy-bear", "sits beside a teddy bear and points a paw toward a completely blank open book", "Today's class has one student and zero homework.", "#AICat #TeacherCat #CuteCats"),
    ("packing-backpack", "neatly puts a soft scarf into a miniature backpack and closes it", "Packed and ready for a very short adventure.", "#AICat #AdventureCat #CatTok"),
    ("sorting-boardgames", "carefully arranges colorful blank board-game pieces inside a small box", "Game night organiser takes the rules very seriously.", "#AICat #GameNight #FunnyCats"),
    ("folding-shopping-bags", "neatly folds colorful reusable shopping bags on a kitchen table", "The bag folding championship has a new winner.", "#AICat #OrganizedCat #CuteCats"),
    ("checking-recipe-book", "turns a page of an entirely blank recipe book and points toward a bowl of flour", "Chef's secret ingredient? More treats.", "#AICat #CatChef #FunnyCats"),
    ("making-sushi-roll", "carefully rolls pretend felt sushi pieces together on a bamboo mat", "The tiny sushi chef has prepared today's special.", "#AICat #SushiCat #CuteCats"),
    ("fluffing-pillow", "pats a big soft pillow until it is perfectly fluffy and sits down proudly", "An elite-level expert in pillow comfort.", "#AICat #CozyCat #CatTok"),
]

# Appearance, backgrounds, and activity are three independent cycles.
# Their combined cycle is lcm(100, 16, 17) = 6800 posting slots,
# which exceeds 15 * 365 = 5475 possible videos in a year.
CAT_LOOKS = [
    "ginger tabby British Shorthair with copper eyes",
    "fluffy solid black domestic longhair with amber eyes",
    "black-and-white tuxedo domestic shorthair with green eyes",
    "silver tabby American Shorthair with dark stripes",
    "cream-colored British Shorthair with honey-colored eyes",
    "white Persian with soft long fur and blue eyes",
    "blue-gray Russian Blue with emerald eyes",
    "calico domestic shorthair with black, ginger and white patches",
    "tortoiseshell domestic shorthair with mottled black and orange fur",
    "chocolate-brown Burmese with golden eyes",
    "seal-point Siamese with deep blue eyes and dark ears",
    "fluffy seal-bicolor Ragdoll with bright blue eyes",
    "golden spotted Bengal with lively green eyes",
    "brown tabby Maine Coon with a fluffy ruff and tufted ears",
    "ginger-and-white domestic shorthair with white socks",
    "dilute calico domestic shorthair with gray, cream and white patches"
]
ENVIRONMENT_STYLES = [
    "soft sage-green and oak home decor",
    "warm honey-colored timber details",
    "clean Scandinavian whites and beige textiles",
    "pale blue and white coastal interior details",
    "sunny pale-yellow and cream decor",
    "soft lavender and natural linen details",
    "warm terracotta and earthy ceramics",
    "calm pastel mint-green surroundings",
    "subtle vintage cottage furnishing details",
    "minimalist pale birchwood and white palette",
    "natural rattan and soft cream textiles",
    "muted teal and brushed brass details",
    "welcoming peach and ivory color accents",
    "soft dusty-rose and warm walnut color palette",
    "fresh seafoam-green and stone-gray palette",
    "subtle navy-blue and white decorative details",
    "warm caramel and muted beige details"
]
CAPTION_ENDINGS = (
    "What should this little helper try next?",
    "Would you hire this tiny professional?",
    "How would your cat handle this job?",
    "Give this little worker a rating out of ten!",
    "What should we call this very serious expert?",
    "Tag someone who needs a laugh today!"
)

def slot_number(date_stamp: str, slot: int) -> int:
    daynum = dt.date.fromisoformat(
        f"{date_stamp[:4]}-{date_stamp[4:6]}-{date_stamp[6:]}"
    ).toordinal()
    if not 0 <= slot < 15:
        raise ValueError("Invalid daily slot")
    return daynum * 15 + slot

def holiday_slot(day: dt.date):
    if HOLIDAY_START <= day <= HOLIDAY_END:
        return 11 if day == HOLIDAY_START else 10
    return None


def holiday_scene(date_stamp: str, slot: int):
    day = dt.datetime.strptime(date_stamp, "%Y%m%d").date()
    if holiday_slot(day) != slot:
        return None
    return HOLIDAY_SCENES[(day - HOLIDAY_START).days]


def choose_look(date_stamp: str, slot: int):
    festive = holiday_scene(date_stamp, slot)
    if festive:
        return festive[1]
    serial = slot_number(date_stamp, slot)
    return CAT_LOOKS[serial % len(CAT_LOOKS)]

def choose_environment(date_stamp: str, slot: int):
    serial = slot_number(date_stamp, slot)
    return ENVIRONMENT_STYLES[serial % len(ENVIRONMENT_STYLES)]


def utc_slot(now: Optional[dt.datetime] = None):
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("UTC-aware time required")
    now = now.astimezone(dt.timezone.utc)
    index = (now.hour * 60 + now.minute) // SLOT_MINUTES
    if not 0 <= index < 15:
        raise ValueError("Invalid slot index")
    return now.strftime("%Y%m%d"), index

def choose_scene(date_stamp: str, slot: int):
    festive = holiday_scene(date_stamp, slot)
    if festive:
        slug, look, action, hook = festive
        return slug, action, hook, "#AICat #ChristmasCats #HolidayCats"
    return SCENES[slot_number(date_stamp, slot) % len(SCENES)]

def output_paths(date_stamp: str, slot: int, slug: str):
    stem = f"new-ai-cat-{date_stamp}-s{slot:02d}-{slug}"
    return DEST / (stem + ".mp4"), DEST / (stem + ".json")

def video_prompt(action: str, look: str = CAT_LOOKS[0],
                 environment: str = ENVIRONMENT_STYLES[0]):
    return (
        "Create an entirely original AI-generated moving video of ONE highly "
        "photorealistic living " + look + " CAT, with accurate real "
        "feline eyes, fur, whiskers and paws. The cat behaves like a cheerful little "
        "human in a delightfully absurd but safe way: it " + action + ". "
        "The cat's action and moving paws are clearly visible, with physical "
        "movement throughout the shot. ONE stable continuously moving cinematic "
        "shot, detailed realistic environment naturally suited to the action, "
        "styled with " + environment + ", natural-looking lighting, "
        "centered subject and action so it can be cropped into a vertical 9:16 "
        "TikTok video. Wholesome, friendly, funny, charming, non-offensive, "
        "family-friendly, no human actors, no cruelty, no distress, no dangerous "
        "behavior, no politics, no brand names. COMPLETELY SILENT: absolutely "
        "no soundtrack, music, voice, speech or sound effects. "
        "Absolutely NO text, letters, numbers, subtitles, captions, speech bubbles, "
        "signs, logo, watermark, interface or written words anywhere in the frames. "
        "NO cartoon, NO anime, NO 3D stylization, NO slides, NO still images. "
        "Real lifelike physical cat motion only."
    )

def festive_video_prompt(action: str, look: str, environment: str) -> str:
    return (
        f"Photorealistic phone footage of one naturally moving {look}, in a quiet home "
        f"with {environment}. A few steady warm fairy lights and out-of-focus evergreen "
        f"branches give the room a recognizable secular holiday look from the first frame. The cat {action}. "
        "Keep the decorations fixed in the background. Secular winter holiday styling only: no religious "
        "symbols, figures, worship, religious scenes or observances. Normal four-legged "
        "feline anatomy and movement; no human gestures, clothing or upright posture. "
        "Quiet natural motion at normal speed, centered portrait framing, locked camera "
        "at cat height, no angle or lighting changes. The same prop is present from the "
        "first frame to the last in the same place, shape and color. Nothing appears, "
        "vanishes, duplicates, or moves without visible physical contact. Fixed decorations and the named prop only. "
        "COMPLETELY SILENT. NO text, logos, people, flicker, subtitles, or animation. "
        "NO cartoon or synthetic toy-like fur."
    )


def run(cmd, timeout=120):
    return subprocess.run(cmd, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=timeout)

def take_video_from_result(result):
    """Gradio Spaces return either a file path or a nested video component."""
    def find_file(value):
        if isinstance(value, str):
            path = Path(value)
            return path if path.is_file() else None
        if isinstance(value, dict):
            for key in ("path", "video", "name"):
                if key in value:
                    found = find_file(value[key])
                    if found:
                        return found
        if isinstance(value, (list, tuple)):
            for item in value:
                found = find_file(item)
                if found:
                    return found
        return None

    path = find_file(result)
    if path is None:
        raise RuntimeError("AI generation produced no local playable video")
    return path

def obtain_generated_video(prompt: str, seed: int):
    from gradio_client import Client
    failures = []
    # Account-free public model APIs, documented by their open-source clients.
    # Fail over on missing capacity, API errors or invalid output. Hugging Face
    # may enforce a SHARED anonymous ZeroGPU budget across all three Spaces.
    # Never rotate identities or API tokens to bypass provider quotas.
    models = (
        "mastaP/wan22-remix-sfw-t2v",
        "Lightricks/LTX-2.5",
        "Lightricks/ltx-video-distilled",
    )
    for model in models:
        try:
            print("AI_VIDEO_ATTEMPT", model, flush=True)
            client = Client(model)
            if model == "mastaP/wan22-remix-sfw-t2v":
                result = client.predict(prompt, api_name="/generate_video")
            elif model == "Lightricks/LTX-2.5":
                result = client.predict(
                    prompt, None, 512, 896, 5.0, seed & 0x7fffffff,
                    "conv", False, False, False, api_name="/run")
            else:
                # Public API: github.com/umer-un/prompt-to-video,
                # src/lib/hf-space.ts (text_to_video, 13 positional arguments).
                result = client.predict(
                    prompt, "worst quality, blurry, distorted, watermark",
                    "", "", 896, 512, "text-to-video", 3.5, 9,
                    seed & 0xffffffff, False, 1, True,
                    api_name="/text_to_video")
            path = take_video_from_result(result)
            if path.stat().st_size < 25000:
                raise RuntimeError("Generated video file too small")
            return path, model
        except Exception as exc:
            # Public GPU providers sometimes fail; never substitute old media.
            failures.append(f"{model}: {type(exc).__name__} {str(exc)[:160]}")
            print("AI_VIDEO_PROVIDER_FAILED", failures[-1], flush=True)
    raise RuntimeError("No free AI video provider available for this slot: " +
                       " | ".join(failures))

def validate_video(path: Path):
    probe = json.loads(run(["ffprobe", "-v", "error", "-show_streams",
                            "-show_format", "-of", "json", str(path)], timeout=35).stdout)
    streams = probe.get("streams", [])
    videos = [v for v in streams if v.get("codec_type") == "video"]
    if len(videos) != 1 or any(v.get("codec_type") == "audio" for v in streams):
        raise ValueError("Only one VIDEO stream and NO AUDIO permitted")
    stream = videos[0]
    duration = float(probe["format"]["duration"])
    width, height = int(stream["width"]), int(stream["height"])
    fps_num, fps_den = [int(x) for x in stream.get("avg_frame_rate", "0/1").split("/")]
    fps = fps_num / max(1, fps_den)
    if width != 720 or height != 1280 or stream.get("codec_name") != "h264":
        raise ValueError("Expected 720x1280 H264")
    if not MIN_STORY_SECONDS <= duration <= 25 or not 24 <= fps <= 30:
        raise ValueError("Invalid duration or framerate")
    if path.stat().st_size < 40000:
        raise ValueError("Missing image detail")
    return {"seconds": round(duration, 2), "fps": round(fps, 2),
            "width": width, "height": height, "audio_streams": 0,
            "bytes": path.stat().st_size}

def is_completed_candidate(path: Path) -> bool:
    if "-christmas-" not in path.stem:
        return True
    try:
        m = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        return int(m.get("unique_original_shots", 0)) >= 3
    except (ValueError, TypeError, OSError):
        return False


def next_due_slot(now: Optional[dt.datetime] = None):
    """Return oldest unfinished, already-due slot, including previous UTC days.

    A failed video is NOT marked complete. Once a public model has free GPU
    again, a later scheduled execution can generate the missed *unique* clip.
    Returning None means nothing is currently due. A produced clip is counted
    only by its validated MP4, never by a successful workflow exit status.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    date_stamp, latest_due = utc_slot(now)
    today = dt.date(int(date_stamp[:4]), int(date_stamp[4:6]),
                    int(date_stamp[6:]))
    existing = set()
    for clip in DEST.glob("new-ai-cat-*-s??-*.mp4"):
        match = re.fullmatch(
            r"new-ai-cat-(\d{8})-s(\d{2})-.+\.mp4", clip.name)
        if match and is_completed_candidate(clip):
            existing.add((match.group(1), int(match.group(2))))
    festive_slot = holiday_slot(today)
    if (festive_slot is not None and festive_slot <= latest_due
            and (date_stamp, festive_slot) not in existing):
        # Give today's single festive episode priority once its slot is due.
        return date_stamp, festive_slot
    # Finish an already-started ORIGINAL multi-shot film before consuming
    # today's free GPU quota on an unrelated new one.
    # Only persisted recovery shots qualify; historic 3-second posts do not.
    if today >= RECOVERY_START_DAY:
        parts_dir = DEST / "story-parts"
        for item in sorted(parts_dir.glob("new-ai-cat-????????-s??-*")):
            match = re.fullmatch(r"new-ai-cat-(\d{8})-s(\d{2})-.+", item.name)
            if not match or not item.is_dir():
                continue
            stamp, slot = match.group(1), int(match.group(2))
            try:
                episode_day = dt.datetime.strptime(stamp, "%Y%m%d").date()
            except ValueError:
                continue
            if (RECOVERY_START_DAY <= episode_day <= today and
                slot in RECOVERY_SLOTS and
                not item.name.split("-s", 1)[-1].split("-", 1)[-1].startswith("christmas-") and
                (stamp, slot) not in existing and
                any(item.glob("shot??.mp4"))):
                print("RESUME_UNFINISHED_ORIGINAL_STORY", stamp, slot, flush=True)
                return stamp, slot
    # Keep the two explicitly requested missed posting windows in the queue
    # after UTC midnight, without resubmitting any already completed video.
    if today >= RECOVERY_PRIORITY_BACKFILL_DAY:
        catchup_stamp = RECOVERY_PRIORITY_BACKFILL_DAY.strftime("%Y%m%d")
        for slot in RECOVERY_PRIORITY_BACKFILL_SLOTS:
            if (catchup_stamp, slot) in existing:
                continue
            if today > RECOVERY_PRIORITY_BACKFILL_DAY or slot <= latest_due:
                print("PRIORITY_BACKFILL_UNPUBLISHED_STORY",
                      catchup_stamp, slot, flush=True)
                return catchup_stamp, slot
    # Do not regenerate historic short posts or fill other old unstarted slots.
    if today >= RECOVERY_START_DAY:
        for slot in RECOVERY_SLOTS:
            if slot <= latest_due and (date_stamp, slot) not in existing:
                return date_stamp, slot
        return None
    day = BACKFILL_START_DAY
    while day <= today:
        stamp = day.strftime("%Y%m%d")
        first_slot = BACKFILL_START_SLOT if day == BACKFILL_START_DAY else 0
        last_slot = latest_due if day == today else 14
        for slot in range(first_slot, last_slot + 1):
            if (stamp, slot) not in existing:
                return stamp, slot
        day += dt.timedelta(days=1)
    return None



def recover_one_fresh_shot_from_quota(source: Path, output: Path, sidecar: Path,
                                       date_stamp: str, slot: int, prompt: str,
                                       action: str, look: str, environment: str,
                                       hook: str, tags: str):
    """Emergency 9s slow-motion edit of one UNPUBLISHED original generated shot.

    This does not loop footage or relabel a single shot as three shots.
    Only a validated, silent, freshly staged original can be used.
    """
    if not source.is_file() or output.exists():
        return False
    try:
        probe = json.loads(run(["ffprobe", "-v", "error", "-show_streams",
                                "-show_format", "-of", "json", str(source)], timeout=30).stdout)
        streams = probe.get("streams", [])
        videos = [s for s in streams if s.get("codec_type") == "video"]
        length = float(probe.get("format", {}).get("duration", 0))
        if (len(videos) != 1 or any(s.get("codec_type") == "audio" for s in streams)
                or videos[0].get("codec_name") != "h264"
                or int(videos[0].get("width", 0)) != 720
                or int(videos[0].get("height", 0)) != 1280
                or not 2.8 <= length <= 8.0 or source.stat().st_size < 40000):
            return False
    except (ValueError, TypeError, KeyError, OSError):
        return False

    factor = 9.7 / length
    intermediate = output.with_suffix(".rescue.tmp.mp4")
    try:
        # Motion-compensated temporal interpolation, NOT a freeze, replay or loop.
        # 540px interpolation keeps CPU processing within GitHub Actions runtime.
        run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
             "-i", str(source), "-an", "-vf",
             f"scale=540:960,setpts={factor:.6f}*(PTS-STARTPTS),"
             "minterpolate=fps=25:mi_mode=mci:mc_mode=obmc:me_mode=bidir,"
             "scale=720:1280",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             str(intermediate)], timeout=180)
        intermediate.replace(output)
        report = validate_video(output)
        sidecar.write_text(json.dumps({
            "generated_with": ["saved_original_zeroGPU_AI_video", "FFmpeg_motion_interpolation"],
            "unique_original_shots": 1,
            "quota_rescue_slow_motion": True,
            "source_original_video_seconds": round(length, 2),
            "source_original_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "no_repeated_or_looped_footage": True,
            "original_text_to_video": True,
            "no_stock_footage": True,
            "no_added_text_or_subtitles": True,
            "no_audio_verified": True,
            "concept": action,
            "cat_appearance": look,
            "environment_style": environment,
            "caption": (hook.strip() + " " +
                        CAPTION_ENDINGS[slot_number(date_stamp, slot) % len(CAPTION_ENDINGS)] +
                        " " + tags + " #AIGenerated").strip(),
            "prompt": prompt,
            "utc_day": date_stamp, "scheduled_slot": slot,
            "validation": report
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("ORIGINAL_UNPUBLISHED_QUOTA_RESCUE_SUCCESS", str(output),
              "original_shots=1 slow_motion=True", flush=True)
        return True
    except Exception:
        output.unlink(missing_ok=True)
        sidecar.unlink(missing_ok=True)
        raise
    finally:
        intermediate.unlink(missing_ok=True)

def generate():
    due = next_due_slot()
    if due is None:
        print("ALL_DUE_AI_SLOTS_ALREADY_HAVE_VIDEOS", flush=True)
        return
    date_stamp, slot = due
    # Never post a second film for an already generated slot.
    if any(is_completed_candidate(p) for p in
           DEST.glob(f"new-ai-cat-{date_stamp}-s{slot:02d}-*.mp4")):
        print("EXISTING_AI_SLOT_VIDEO_NO_REGENERATION", date_stamp, slot, flush=True)
        return
    slug, action, hook, tags = choose_scene(date_stamp, slot)
    look = choose_look(date_stamp, slot)
    environment = choose_environment(date_stamp, slot)
    festive = holiday_scene(date_stamp, slot)
    output, sidecar = output_paths(date_stamp, slot, slug)
    story_stem = output.stem
    if festive and output.exists() and not is_completed_candidate(output):
        # Keep the earlier draft intact and reuse its independently generated shots.
        output = output.with_name(output.stem + "-complete.mp4")
        sidecar = output.with_suffix(".json")
    if output.exists():
        print("EXISTING_AI_SLOT_VIDEO_NO_REGENERATION", output, flush=True)
        return
    prompt = (festive_video_prompt(action, look, environment) if festive
              else video_prompt(action, look, environment))
    seed = int.from_bytes(hashlib.sha256(
        (date_stamp + str(slot)).encode()).digest()[:4], "big")
    output.parent.mkdir(parents=True, exist_ok=True)
    models = []
    normalized_hashes = set()
    # Keep each newly generated original shot between workflow runs.
    # Anonymous free GPU quotas can expire after just one generation.
    # Without persistence a failed second shot would waste the first forever.
    moments = (
        "Shot ONE of three: the cat approaches its task; visible anticipation and motion, "
        "establishing composition, camera at a medium distance.",
        "Shot TWO of three: the same kind of cat actively performs the described task, "
        "clear paw and object movement, camera at a closer perspective.",
        "Shot THREE of three: the same kind of cat completes its task and gives an "
        "expressive pleased reaction, camera at a wider angle.",
    )
    if festive:
        moments = (
            "One continuous shot. Begin with the exact same prop in its fixed position and show the cat approaching slowly.",
            "One continuous shot with the same framing and props. Show the cat's natural interaction without any new objects.",
            "One continuous shot with the same framing and props. Let the cat settle naturally and end on its quiet reaction.",
        )
    part_dir = DEST / "story-parts" / story_stem
    part_dir.mkdir(parents=True, exist_ok=True)
    try:
        clips = []
        for index, moment in enumerate(moments):
            segment = part_dir / f"shot{index:02d}.mp4"
            if segment.exists():
                # Never assume a previous GitHub run saved valid media.
                try:
                    probe = json.loads(run([
                        "ffprobe", "-v", "error", "-show_streams",
                        "-show_format", "-of", "json", str(segment)
                    ], timeout=30).stdout)
                    streams = probe.get("streams", [])
                    picture = [s for s in streams if s.get("codec_type") == "video"]
                    length = float(probe.get("format", {}).get("duration", 0))
                    if (len(picture) != 1 or
                        any(s.get("codec_type") == "audio" for s in streams) or
                        picture[0].get("codec_name") != "h264" or
                        int(picture[0].get("width", 0)) != 720 or
                        int(picture[0].get("height", 0)) != 1280 or
                        not 2.8 <= length <= 8 or segment.stat().st_size < 40000):
                        raise ValueError("Invalid staged original shot")
                except Exception:
                    segment.unlink(missing_ok=True)
                    print("DISCARDED_INVALID_STORY_PART", index, flush=True)
            if segment.exists():
                model = "validated_saved_original_shot"
                print("RESUMED_STORY_PART", index, flush=True)
            else:
                raw, model = obtain_generated_video(
                    prompt + " " + moment, seed + index * 7919)
                temp = segment.with_suffix(".partial.mp4")
                try:
                    run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                         "-i", str(raw), "-map", "0:v:0",
                         "-vf", "crop='min(iw,ih*9/16)':ih:(iw-ow)/2:0,scale=720:1280:flags=lanczos,fps=25",
                         "-t", "7", "-an", "-c:v", "libx264", "-preset", "veryfast",
                         "-crf", "22", "-pix_fmt", "yuv420p",
                         "-movflags", "+faststart", str(temp)], timeout=130)
                    if temp.stat().st_size < 40000:
                        raise RuntimeError("Generated story shot is empty")
                    temp.replace(segment)
                finally:
                    temp.unlink(missing_ok=True)
                print("NEW_STORY_PART", str(segment.relative_to(ROOT)), flush=True)
            fingerprint = hashlib.sha256(segment.read_bytes()).hexdigest()
            if fingerprint in normalized_hashes:
                raise RuntimeError("Provider returned repeated footage")
            normalized_hashes.add(fingerprint)
            models.append(model)
            clips.append(segment)
        with tempfile.TemporaryDirectory(prefix="cat-story-join-") as folder:
            concat_list = Path(folder) / "story.txt"
            concat_list.write_text(
                "".join(f"file '{segment}'\n" for segment in clips),
                encoding="utf-8")
            run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "concat", "-safe", "0", "-i", str(concat_list),
                 "-an", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "22", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", str(output)], timeout=130)
        report = validate_video(output)
        details = {
            "generated_with": models,
            "unique_original_shots": len(models),
            "no_repeated_or_looped_footage": True,
            "original_text_to_video": True,
            "no_stock_footage": True,
            "no_added_text_or_subtitles": True,
            "no_audio_verified": True,
            "concept": action,
            "cat_appearance": look,
            "environment_style": environment,
            "content_variety_cycle_slots": 6800,
            "caption": (hook.strip() + " " +
                        CAPTION_ENDINGS[slot_number(date_stamp, slot) % len(CAPTION_ENDINGS)] +
                        " " + tags + " #AIGenerated").strip(),
            "prompt": prompt,
            "utc_day": date_stamp,
            "scheduled_slot": slot,
            "validation": report
        }
        sidecar.write_text(json.dumps(details, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
        print("NEW_SILENT_AI_CAT_SUCCESS", json.dumps({
            "video": str(output.relative_to(ROOT)), "metadata": str(sidecar.relative_to(ROOT)),
            "models": models, **report
        }), flush=True)
    except Exception as exc:
        output.unlink(missing_ok=True)
        sidecar.unlink(missing_ok=True)
        # When all shared free GPU providers hit quota, publish a NEW original
        # shot as a truthful slow-motion edit rather than pretending it has
        # three shots, looping footage, or leaving TikTok empty again.
        if not festive and "quota" in str(exc).lower():
            staged = part_dir / "shot00.mp4"
            try:
                if recover_one_fresh_shot_from_quota(
                    staged, output, sidecar, date_stamp, slot, prompt,
                    action, look, environment, hook, tags):
                    return
            except Exception as rescue_exc:
                print("ORIGINAL_QUOTA_RESCUE_FAILED:", str(rescue_exc)[:240],
                      file=sys.stderr, flush=True)
        raise

if __name__ == "__main__":
    try:
        generate()
    except Exception as exc:
        print("NEW_SILENT_AI_CAT_FAILED:", str(exc)[:500], file=sys.stderr)
        # No fake output: next run may work when free GPU quota returns.
        sys.exit(1)

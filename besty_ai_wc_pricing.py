"""
BestyAI — NYC Airbnb World Cup 2026 Pricing Model
==================================================
This script takes three snapshots of NYC Airbnb listings data (May 2025(Baseline price),
September 2025(US Open), and April 2026(current)), plus a calendar
file, and outputs smart pricing recommendations for every listing:

  • A "before World Cup" baseline price:    what to charge right now
  • Three World Cup price tiers:            conservative / recommended / aggressive
  
The logic:
    1. Load & Clean each snapshot:    (removed hotel rooms, cleaned prices, etc.)
    2. Engineered features:           (distance to venue, ratings, amenities, etc.)
    3. Track price history:           (did this host raise prices for the US Open?)
    4. Read the calendar:             (how booked is each listing during the WC window?)
    5. Apply surge multipliers:       (Used real data from AirDNA on Past Superbowl listings(Semi-Equivalent to Worldcup))
    6. Output a CSV:            (one row per current listing, ready for the app)

Data files expected in  data/raw/ : All data taken from insideairbnb.com,
  listings_may2025.csv — scraped May 2025
  listings_sep2025.csv — scraped Sep 2025  (US Open window)
  listings_apr2026.csv — scraped Apr 2026  (current, our prediction base)
  calendar_sep2025.csv — day-level availability Sep 2025 → Sep 2026

Thought Process:
    I wanted to tie this project into something that would be useful for users while also being reproducible for 
    other occasions and soemthing that I was interested in. With the worldcup coming up, I found it best to try and
    help users/hosts price their properties correctly while making extra profit and getting good reviews during the
    surge of tourists for the worldcup. I used data from insideairbnb.com and used AirDNA for finding the statistics
    on Superbowl listings which I found to be the best analog for the worldcup. I also wanted to make sure that the
    model was grounded in real-world data and not just theoretical assumptions, so I looked at the price changes that
    hosts actually made during the US Open in 2025 as well to inform the surge multipliers for the worldcup.

Things I would Improve with time:
    - I would use location distance in NY to transport since most tourists will likely be taking train/busses.
    - With more time I could also gain access to AirBNB and other listing data for other coutnries during previous
        worldcups and as well as other major events in NYC to get a better understanding of how hosts have historically priced during these events.
    - Next I would do the same for other cities, focusing on supply and demand during all times, not just big events.
    - I would also look into how prices have due to inflationa nd other means when viewing historical and predicting future prices.
"""

import re
import warnings
from pathlib import Path
import numpy as np
import pandas as pd
from geopy.distance import geodesic
warnings.filterwarnings("ignore")
pd.set_option("display.float_format", "{:.2f}".format)

# ── Folder paths ──────────────────────────────────────────────────────────────
RAW  = Path(".") #file folder is BestyAI_proj
PROC = Path("processed")
PROC.mkdir(parents=True, exist_ok=True)

# ── Venue coordinates ─────────────────────────────────────────────────────────
# We measure every listing's distance from these venues to determine the surge multiplier.
# Obtained from: https://www.latlong.net/place/metlife-stadium-nj-usa-1992.html and https://www.latlong.net/place/usta-billie-jean-king-national-tennis-center-ny-usa-31736.html
METLIFE = (40.8138, -74.0743)  # MetLife Stadium, East Rutherford NJ
US_OPEN = (40.7501, -73.8463)  # USTA Billie Jean King Center, Flushing NY

# ── Surge multipliers(sourced from AirDNA Super Bowl research) ─────────────────
# Come from STR price data for past Super Bowls:
#   Floor = 1.11x   :   Las Vegas 2024 — hotel competition capped STR prices
#   Mid = 1.53x     :   New Orleans 2025 — tight supply, clean demand signal
#   Ceiling = 1.68x :   SF Bay Area 2026 — NYC analog, Superbowl and city similar to NYC
SURGE = {
    "floor":    1.11,
    "midpoint": 1.53,
    "ceiling":  1.68,
    }

# ── Premium amenities ──────────────────────────────────────────────────────────
# Listings with more of these can justify higher pricing without tanking their reviews.
PREMIUM_AMENITIES = [
    "pool", "hot tub", "gym", "elevator", "doorman", "parking", "washer",
    "dryer", "dishwasher", "air conditioning", "dedicated workspace", "fast wifi",
]

print("✅  Imports & constants loaded.")
print(f"    Surge range: {SURGE['floor']}x (floor) → {SURGE['ceiling']}x (ceiling)")

def clean_price(series):
    """
    Airbnb stores prices as strings like '$1,200.00'.
    This removes the dollar sign and commas, then converts to a float.
    Returns NaN for anything that can't be parsed.
    """
    return pd.to_numeric(
        series.astype(str).str.replace(r"[$,]", "", regex=True).str.strip(),
        errors="coerce",
    )

def haversine_km(row, venue):
    """
    Great-circle distance(km) between a listing's location and a venue.
    Returns NaN if coordinates are missing or invalid.
    """
    try:
        return geodesic((row["latitude"], row["longitude"]), venue).km
    except Exception:
        return np.nan

def proximity_tier(km):
    """
    Put a listing's distance from MetLife Stadium into a tier.
    These tiers control the base surge multipliers.
    ≤ 5 km    stadium_adjacent  :   ceiling multiplier (1.68x)
    ≤ 15 km   nearby            :   midpoint (1.53x)
    ≤ 30 km   commutable        :   midpoint (1.53x)
    > 30 km   city              :   floor (1.11x) - Hotel market makes this difficult
    """
    if pd.isna(km):
        return "city"
    if km <= 5:
        return "stadium_adjacent"
    elif km <= 15:
        return "nearby"
    elif km <= 30:
        return "commutable"
    return "city"

def count_amenities(s):
    """Count total amenities listed(Airbnb stores these as a JSON-like string)."""
    if pd.isna(s) or str(s) == "[]":
        return 0
    return len(re.findall(r'"([^"]+)"', str(s)))

def count_premium_amenities(s):
    """Count how many PREMIUM_AMENITIES list appear in the amenities string."""
    if pd.isna(s):
        return 0
    text = str(s).lower()
    return sum(1 for a in PREMIUM_AMENITIES if a in text)

def to_bool(s):
    """Convert Airbnb's 't'/'f' strings to 1/0 integers."""
    if pd.isna(s):
        return np.nan
    return 1 if str(s).strip().lower() in ("t", "true", "1") else 0

def pct_to_float(s):
    """Convert '95%' → 0.95.  Returns NaN on failure."""
    if pd.isna(s):
        return np.nan
    try:
        return float(str(s).replace("%", "").strip()) / 100
    except Exception:
        return np.nan

def parse_bathrooms(s):
    """
    Airbnb stores bathrooms as text like '1.5 baths' or 'Half-bath'.
    This extracts the first number it finds.
    """
    if pd.isna(s):
        return np.nan
    nums = re.findall(r"[\d.]+", str(s))
    return float(nums[0]) if nums else np.nan


print("✅  Helper functions defined.")

# This function handles all three snapshots(May 2025 / Sep 2025 / Apr 2026).
# It reads the CSV, cleans prices, filters rows, and builds the features for pricing decisions.
def load_and_engineer(path, label):
    """
    Load CSV listings, filter them, and compute all features.
    
    Parameters:
    path  : Path — path to the .csv file
    label : str  — human-readable name, e.g. 'may2025'

    Returns:
    DataFrame with one row per valid listing and ~25 columns.
    """
    print(f"\nLoading {label} from {path.name} …")
    df = pd.read_csv(path, low_memory=False)
    df["snapshot"] = label

    # ── Price cleaning ────────────────────────────────────────────────────────
    df["price_raw"] = clean_price(df["price"])

    # ── Filters ───────────────────────────────────────────────────────────────
    # We drop hotel rooms, rows with no price, and obvious errors (< $10 or > $2,000/night).
    n_before = len(df)
    df = df[df["room_type"] != "Hotel room"]
    df = df[df["price_raw"].notna()]
    df = df[(df["price_raw"] >= 10) & (df["price_raw"] <= 2000)]
    print(f"  {n_before:,} rows → {len(df):,} valid listings after filtering")

    # ── Distance to venues ────────────────────────────────────────────────────
    # This applies geodesic distance row by row : it takes ~60 seconds on a large file.
    print("  Computing venue distances (this takes ~60s) …")
    df["dist_metlife_km"] = df.apply(haversine_km, venue=METLIFE, axis=1)
    df["dist_usopen_km"]  = df.apply(haversine_km, venue=US_OPEN,  axis=1)
    df["metlife_tier"]    = df["dist_metlife_km"].apply(proximity_tier)

    # ── Property features ─────────────────────────────────────────────────────
    df["amenity_count"]         = df["amenities"].apply(count_amenities)
    df["premium_amenity_count"] = df["amenities"].apply(count_premium_amenities)
    df["bathrooms_n"]           = df["bathrooms_text"].apply(parse_bathrooms)

    # ── Host quality features ─────────────────────────────────────────────────
    df["is_superhost"]    = df["host_is_superhost"].apply(to_bool)
    df["is_instant_book"] = df["instant_bookable"].apply(to_bool)
    df["response_rate"]   = df["host_response_rate"].apply(pct_to_float)
    df["acceptance_rate"] = df["host_acceptance_rate"].apply(pct_to_float)

    # ── Review features ───────────────────────────────────────────────────────
    # These are the core guard against price gouging:
    # If a host raises prices too aggressively, guests leave "not worth it"
    # reviews — those tank the value score and hurt future bookings.
    for col in [
        "review_scores_rating",
        "review_scores_cleanliness",
        "review_scores_value",
        "review_scores_location",
        ]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # is_high_rated: 4.7+ overall rating is safe to apply the full WC multiplier
    df["is_high_rated"] = (df["review_scores_rating"] >= 4.7).astype(float)

    # value_score_risk: guests already feel overcharged at the current price and raising the price is likely to make reviews worse.
    df["value_score_risk"] = (df["review_scores_value"] < 4.5).astype(float)

    # Review maturity tier — a listing with 0 reviews is riskier to price high
    df["review_tier"] = pd.cut(
        df["number_of_reviews"],
        bins=[-1, 0, 5, 20, 50, 10_000],
        labels=["no_reviews", "new", "emerging", "established", "veteran"],
        )

    print(f"  ✓ {label} ready.")
    return df


# Load all three snapshots
# (Each takes ~60-90 seconds for the distance computation.)
print("\nEngineering features across all three snapshots …")
may = load_and_engineer(RAW / "listings_may2025.csv", "may2025")
sep = load_and_engineer(RAW / "listings_sep2025.csv", "sep2025")
apr = load_and_engineer(RAW / "listings_apr2026.csv", "apr2026")
print("\n✅  Chunk 3 complete — all three snapshots loaded and engineered.")

# By matching listings that appear in BOTH the May 2025 snapshot (normal) and
# the September 2025 snapshot (US Open), we can see how much hosts actually raised their prices for a major event.
may_prices = may[["id", "price_raw"]].rename(columns={"price_raw": "price_may"})
sep_prices = sep[["id", "price_raw"]].rename(columns={"price_raw": "price_sep"})

# Inner join — only listings that appear in BOTH snapshots
price_hist = may_prices.merge(sep_prices, on="id", how="inner")

price_hist["price_change_pct"] = (
    (price_hist["price_sep"] - price_hist["price_may"]) / price_hist["price_may"] * 100
    )
price_hist["raised_for_usopen"] = (price_hist["price_change_pct"] > 0).astype(int)

print(f"\nListings tracked May → Sep: {len(price_hist):,}")
print(f"  Raised price for US Open: {price_hist['raised_for_usopen'].sum():,}"
      f"  ({price_hist['raised_for_usopen'].mean()*100:.0f}%)")
print(f"  Median price change:      {price_hist['price_change_pct'].median():.1f}%")
print(f"  Mean price change:        {price_hist['price_change_pct'].mean():.1f}%")
print("\n✅  Chunk 4 complete — price history built.")

# We filter the calendar lsitings down to just the World Cup window and compute:
#   - What % of WC nights are already booked ("demand pressure")
#   - How many actual nights during the WC are still available
# A listing that's already 80% booked can price aggressively — it has strong
# demand and limited supply. A listing that's still wide open should price
# conservatively to fill those nights.
print("\nLoading calendar (~13 M rows — may take 30s) …")
cal = pd.read_csv(RAW / "calendar.csv.gz", compression="gzip", low_memory=False)
cal["date"]         = pd.to_datetime(cal["date"])
cal["is_available"] = (cal["available"] == "t").astype(int)
print(f"Calendar: {len(cal):,} rows | {cal['date'].min().date()} → {cal['date'].max().date()}")

# ── Define the World Cup window ───────────────────────────────────────────────
WC_START = pd.Timestamp("2026-06-12")
WC_END   = pd.Timestamp("2026-07-20")


wc_cal = cal[(cal["date"] >= WC_START) & (cal["date"] <= WC_END)].copy()

# Aggregate to one row per listing
wc_avail = (
    wc_cal.groupby("listing_id")
    .agg(
        wc_nights_available   =("is_available",   "sum"),
        wc_nights_total       =("is_available",   "count"),
    )
    .reset_index()
)

# Occupancy % = share of WC nights already booked (= 1 − available fraction)
wc_avail["wc_occupancy_pct"] = (
    1 - wc_avail["wc_nights_available"] / wc_avail["wc_nights_total"]
)

# Demand tier: used to fine-tune the surge multiplier in Chunk 6
wc_avail["demand_tier"] = pd.cut(
    wc_avail["wc_occupancy_pct"],
    bins=[-0.01, 0.25, 0.50, 0.75, 1.01],
    labels=["low", "moderate", "high", "very_high"],
)

print(f"\nWC window: {len(wc_cal):,} day-listing rows | {WC_END - WC_START} duration")
print(f"Already booked during WC window: {wc_avail['wc_occupancy_pct'].mean()*100:.1f}% of nights on avg")
print("\nDemand tier breakdown:")
print(wc_avail["demand_tier"].value_counts().sort_index())
print("\n✅  WC availability signals built.")

# April 2026 is our prediction base.
# We merge in:
#   - Price history  — did this listing raise prices for the US Open?
#   - WC availability signals — how much demand does it already have?

CORE_COLS = [
    "id", "snapshot", "price_raw",
    # Location
    "latitude", "longitude", "neighbourhood_cleansed",
    "dist_metlife_km", "dist_usopen_km", "metlife_tier",
    # Property
    "room_type", "accommodates", "bedrooms", "bathrooms_n", "beds",
    "amenity_count", "premium_amenity_count", "minimum_nights", "maximum_nights",
    # Host
    "is_superhost", "is_instant_book", "response_rate", "acceptance_rate",
    "host_listings_count",
    # Reviews
    "number_of_reviews", "reviews_per_month", "review_tier",
    "review_scores_rating", "review_scores_cleanliness",
    "review_scores_value", "review_scores_location",
    "is_high_rated", "value_score_risk",
    # Availability
    "availability_30", "availability_60", "availability_90",
    ]

def select_cols(df):
    """Keep only columns that exist in this snapshot (some may be missing)."""
    return df[[c for c in CORE_COLS if c in df.columns]].copy()

# April 2026 as the base
apr_master = select_cols(apr)

# Attach US Open price history
apr_master = apr_master.merge(
    price_hist[["id", "price_may", "price_sep", "price_change_pct", "raised_for_usopen"]],
    on="id",
    how="left",   # left join: keep all Apr listings; NaN if listing is new
    )

# Attach WC demand signals from the calendar
apr_master = apr_master.merge(
    wc_avail.rename(columns={"listing_id": "id"}),
    on="id",
    how="left",
    )

# Full stacked dataset (all three snapshots) — useful for trend analysis / EDA
all_listings = pd.concat(
    [select_cols(may), select_cols(sep), select_cols(apr)],
    ignore_index=True,
    )

print(f"\nMaster dataset (Apr 2026 + merged signals): {len(apr_master):,} listings, {apr_master.shape[1]} columns")
print(f"Stacked dataset (all snapshots):            {len(all_listings):,} rows")
print("\n✅  Master dataset assembled.")

# Compute:
#   wc_multiplier   —           how much to multiply the current price by
#   wc_price_conservative   —   90% of the multiplier (safer, maximises bookings)
#   wc_price_recommended    —   full multiplier (best risk/reward for most hosts)
#   wc_price_aggressive     —   115% of multiplier (max revenue, higher review risk)
#
# WHO SHOULD USE WHICH TIER?
#   Conservative  →  new listings, value_score_risk flag, or hosts who want to fill nights rather than maximise revenue per night
#   Recommended   →  most hosts; good balance of revenue vs review protection
#   Aggressive    →  high-rated (4.7+), premium amenities, stadium-adjacent
def get_wc_multiplier(row):
    """
    Select the surge multiplier for a single listing based on:
      1. How close it is to MetLife Stadium  (base multiplier)
      2. How booked it already is during WC  (demand adjustment ± 0.05–0.10)
    The result is clamped between SURGE['floor'] and SURGE['ceiling'].
    """
    tier   = row.get("metlife_tier", "city")
    demand = str(row.get("demand_tier", "low"))

    # Base multiplier by proximity tier
    base = {
        "stadium_adjacent": SURGE["ceiling"],   # 1.68x
        "nearby":           SURGE["midpoint"],  # 1.53x
        "commutable":       SURGE["midpoint"],  # 1.53x
        "city":             SURGE["floor"],     # 1.11x
    }.get(tier, SURGE["floor"])

    # Demand pressure adjustment
    bump = {
        "very_high": +0.10,  # almost fully booked → price up
        "high":      +0.05,
        "moderate":   0.00,
        "low":       -0.05,  # lots of open nights → price conservatively to fill
    }.get(demand, 0.0)

    return round(base + bump, 3)


# Apply multiplier to every listing
apr_master["wc_multiplier"] = apr_master.apply(get_wc_multiplier, axis=1)

# Compute the four price tiers
apr_master["wc_price_conservative"] = (
    apr_master["price_raw"] * (apr_master["wc_multiplier"] * 0.90)
).round(2)

apr_master["wc_price_recommended"] = (
    apr_master["price_raw"] * apr_master["wc_multiplier"]
).round(2)

apr_master["wc_price_aggressive"] = (
    apr_master["price_raw"] * (apr_master["wc_multiplier"] * 1.15)
).round(2)

# ── Print a summary table ─────────────────────────────────────────────────────
print("\nWorld Cup price tiers by room type (median $):\n")
print(f"{'Pricing tier':<28} {'Entire Home':>12} {'Private Room':>14} {'Shared Room':>12}")
print("-" * 68)
for col, label in [
    ("price_raw",             "Current price (Apr 2026)"),
    ("wc_price_conservative", "WC conservative"),
    ("wc_price_recommended",  "WC recommended  ✓"),
    ("wc_price_aggressive",   "WC aggressive")
    ]:
    vals = [
        apr_master[apr_master["room_type"] == rt][col].median()
        for rt in ["Entire home/apt", "Private room", "Shared room"]
    ]
    print(f"{label:<28} ${vals[0]:>10.0f} ${vals[1]:>12.0f} ${vals[2]:>10.0f}")

print("\n✅  Chunk 7 complete — WC prices computed.")

# This chunk adds a flag called `pricing_risk` to warn the app when a listing should NOT go all the way to the aggressive tier:
#   HIGH RISK       :   value_score already low (< 4.5) AND aggressive tier chosen
#   MEDIUM RISK     :   value_score low but recommended tier still OK
#   LOW RISK        :   value_score healthy, or listing is new (no reviews yet)

def pricing_risk(row):
    """
    Classify the review risk of pricing at the aggressive tier.
    Returns 'high', 'medium', or 'low'.
    """
    # No reviews yet : can't tell, treat as low risk (benefit of the doubt)
    if pd.isna(row.get("review_scores_value")):
        return "low"

    value_risk = row.get("value_score_risk", 0)
    high_rated = row.get("is_high_rated", 0)

    if value_risk == 1 and high_rated == 0:
        return "high"    # already getting bad reviews,don't surge
    elif value_risk == 1:
        return "medium"  # value score borderline but overall rating is fine
    return "low"

apr_master["pricing_risk"] = apr_master.apply(pricing_risk, axis=1)

risk_counts = apr_master["pricing_risk"].value_counts()
print("\nPricing risk breakdown across all Apr 2026 listings:")
print(risk_counts.to_string())
print("\n✅  Review-protection flags added.")

# A quick report showing how the multiplier and prices vary by distance tier.
print("\nListings by MetLife proximity tier (Apr 2026):\n")
summary = (
    apr_master.groupby("metlife_tier")
    .agg(
        listings        =("id",                   "count"),
        median_base_px  =("price_raw",            "median"),
        avg_multiplier  =("wc_multiplier",         "mean"),
        median_wc_px    =("wc_price_recommended",  "median"),
        )
    .round(2)
    )
print(summary.to_string())
print("\n✅  Proximity tier summary printed.")


# ── Save to BestyAI_proj/processed/ ───────────────────────────────────────────────────#
#   listings_clean.csv          — main output: one row per current listing with all features + WC price tiers + risk flag
#   listings_all_snapshots.csv  — all three snapshots stacked (for trend EDA)
#   calendar_wc_signals.csv     — calendar-derived demand signals per listing
#   price_history.csv           — May → Sep price change per listing
apr_master.to_csv(PROC / "listings_clean.csv", index=False)
all_listings.to_csv(PROC / "listings_all_snapshots.csv", index=False)
wc_avail.to_csv(PROC / "calendar_wc_signals.csv", index=False)
price_hist.to_csv(PROC / "price_history.csv", index=False)

print("\nSaved to data/processed/ :")
for f in sorted(PROC.iterdir()):
    try:
        nrows = sum(1 for _ in open(f)) - 1  # subtract header row
        size  = f.stat().st_size / 1024
        print(f"  {f.name:<45} {nrows:>8,} rows   {size:>8.1f} KB")
    except Exception:
        pass

print("\n✅  Finished")

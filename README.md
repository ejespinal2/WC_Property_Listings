# NYC Airbnb World Cup 2026 Pricing Model

A data-driven pricing recommendation tool for NYC-area Airbnb hosts ahead of the 2026 FIFA World Cup. Built using real listing snapshots from Inside Airbnb, calendar availability data, and surge multipliers anchored to AirDNA's Super Bowl STR research. (ALL FINDINGS CAN BE FOUND UNDER listings_clean.csv; For more info on how to run the code and download the correct files for the script, read the How To Run below)

---

## How to Run

### Requirements

Install dependencies into your virtual environment:

```bash
pip install pandas numpy geopy
```

### File Structure

Place all raw data files directly inside your project folder:
BestyAI_proj/
│
├── wc_pricing.py
├── listings_may2025.csv
├── listings_sep2025.csv
├── listings_apr2026.csv
└── calendar_sep2025.csv.gz

> Data sourced from [insideairbnb.com](https://insideairbnb.com). The calendar file stays `.gz` (compressed); the three listing files should be uncompressed `.csv`.
> Download May 2025 NYC Listings, September 2025 Listings and Calendar, and April 2026 Listings. Rename them accordingly based on the above project folder.

### Running the Script

Open your terminal / PowerShell inside the project folder and run:

```bash
python wc_pricing.py
```

The script will take approximately **5–10 minutes** to run in full — the distance calculations alone take ~60 seconds per snapshot. Four output files will be saved to `BestyAI_proj/processed/` when complete.

### Output Files

| File | Description |
|---|---|
| `listings_clean.csv` | **Main output.** One row per current listing with all features + WC price tiers + risk flag |
| `listings_all_snapshots.csv` | All three snapshots stacked — useful for trend analysis |
| `calendar_wc_signals.csv` | How booked each listing already is during the WC window |
| `price_history.csv` | How much each host raised or lowered prices for the US Open |

---

## How the Code Works

The script processes data in a logical pipeline across six stages:

### 1. Load & Clean Each Snapshot
Three CSV snapshots are loaded — May 2025 (baseline), September 2025 (US Open window), and April 2026 (current). Each goes through the same cleaning process: dollar signs and commas are stripped from price strings, hotel rooms are removed (different market dynamics), and listings below $10 or above $2,000 per night are dropped as likely errors.

### 2. Engineer Features
For every listing the script computes:
- **Distance to MetLife Stadium and the US Open venue** using geodesic (great-circle) distance. This is the single most important signal — proximity to MetLife determines the base surge multiplier.
- **Proximity tier** — listings are bucketed into `stadium_adjacent` (≤5km), `nearby` (≤15km), `commutable` (≤30km), or `city` (>30km).
- **Amenity counts** — both total amenities and a count of premium amenities (pool, gym, doorman, parking, etc.) that justify higher pricing.
- **Host quality signals** — superhost status, instant booking, response rate, acceptance rate.
- **Review flags** — `is_high_rated` (overall score ≥ 4.7, safe to surge) and `value_score_risk` (value score < 4.5, guests already feel overcharged).
- **Review maturity tier** — listings with no reviews are riskier to price aggressively than established ones.

### 3. Track Price History
By matching listings that appear in both the May 2025 and September 2025 snapshots, the script measures how much each host actually raised their price for the US Open. This gives a real-world signal for how the NYC market responds to a major event.

### 4. Read the Calendar
The calendar file contains one row per listing per day showing availability. The script filters it to the World Cup window (June 12 – July 20, 2026) and computes what percentage of those nights are already booked for each listing. Listings with high occupancy already have strong demand signals and can price more aggressively. Listings still wide open should price conservatively to fill nights.

### 5. Apply Surge Multipliers
Each listing receives a surge multiplier based on two factors:

**Base multiplier by proximity to MetLife:**
| Tier | Distance | Multiplier |
|---|---|---|
| Stadium Adjacent | ≤ 5km | 1.68x (ceiling) |
| Nearby | ≤ 15km | 1.53x (midpoint) |
| Commutable | ≤ 30km | 1.53x (midpoint) |
| City | > 30km | 1.11x (floor) |

**Demand pressure adjustment:**
| Demand Tier | WC Occupancy | Adjustment |
|---|---|---|
| Very High | > 75% booked | +0.10 |
| High | 50–75% booked | +0.05 |
| Moderate | 25–50% booked | 0.00 |
| Low | < 25% booked | −0.05 |

Multipliers are anchored to AirDNA's Super Bowl STR research — the closest real-world analog to World Cup demand:
- **Floor 1.11x** — Las Vegas 2024, where deep hotel competition suppressed STR prices
- **Midpoint 1.53x** — New Orleans 2025, tight supply and clean demand signal
- **Ceiling 1.68x** — SF Bay Area 2026, NYC Equivalent during big events like the Super Bowl

### 6. Output Three Price Tiers + Review Risk Flag

**Conservative (×0.90 of multiplier)** — for new listings, hosts with a value score risk flag, or hosts who prioritise filling nights over maximising revenue per night.

**Recommended (full multiplier)** — the best risk/reward balance for most hosts. Captures the surge without significantly raising review risk.

**Aggressive (×1.15 of multiplier)** — for highly rated listings (4.7+), properties with premium amenities, or stadium-adjacent locations where demand far exceeds supply.

A `pricing_risk` flag (`low`, `medium`, `high`) is also added to each listing. Any listing where guests are already leaving "not worth it" reviews at their current price is flagged — raising prices further on these properties will damage their rating and hurt future bookings long after the tournament ends.

---

## Key Pricing Takeaways

**Most NYC hosts are underpricing.** The model recommends a 1.11x–1.68x increase over current April 2026 rates, depending on location. Hosts near MetLife should be closer to the ceiling; hosts in outer NYC boroughs should apply the floor and focus on filling nights.

**The entire tournament window is elevated — not just match days.** Real booking data shows that fans arrive early and leave late, and that non-match days within the window still command significant premiums over typical summer rates. Treat June 12 – July 20 as one elevated pricing window.

**Location relative to MetLife is the biggest lever.** A listing in Jersey City or Newark commands a fundamentally different multiplier than one in Brooklyn — and that's before demand pressure is applied. Hosts near the stadium have significant pricing power that most are not fully using.

**Don't surge if your value score is already at risk.** A bad review cycle triggered by overpricing during the World Cup will cost far more in future lost bookings than the short-term revenue gain. The `pricing_risk` flag in the output identifies these listings.

**Experienced hosts who raised prices for the US Open are the benchmark.** The price history analysis shows what the NYC market actually did during a comparable major event.

---

## Validation Against Current Market Data

The model's recommended multipliers are consistent with what real booking data is showing as of May 2026:

**Deloitte projects a 90% average nightly rate surge** across all host cities, commissioned by Airbnb — this sits between the model's floor (+11%) and midpoint (+53%) for NYC-area listings, which appropriately accounts for the city's deep hotel market, dampening the upper end of STR pricing power. (https://www.airroi.com/blog/world-cup-2026-airbnb-host-earnings)

**The aggressive tier reflects observed luxury pricing.** Fortune and CRE Daily reporting documents luxury NJ properties asking $6,000/night — approximately 140% above their 2025 rates — validating that the top end of the market can support aggressive-tier pricing for premium, well-located properties. (https://fortune.com/2026/03/28/airbnb-nightly-rates-6000-world-cup-housing-frenzy/)

**The floor (1.11x) is well-supported for deep-NYC listings.** NYC's Local Law 18 Airbnb restrictions significantly limit STR supply in the city itself, pushing demand toward NJ-side hosts. This means NYC listings face both hotel competition and supply constraints that cap how much they can surge — exactly what the 1.11x floor is designed to reflect. (https://www.proper.insure/blog/world-cup-airbnb-laws-income-by-city/)

---

## Limitations & Future Improvements

- Transit distance to MetLife (train/bus routes) would be a better proximity signal than straight-line distance for how NYC tourists actually move around
- Direct World Cup STR data from previous tournaments would sharpen the multipliers beyond the Super Bowl analog
- The model does not account for inflation between historical baselines and current pricing
- Expanding to other host cities (Boston, Dallas, Kansas City) would make this generalisable beyond NYC

---

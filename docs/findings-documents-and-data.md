# Findings: documents against data

Checked on 3 December 2026. The ten PDFs and five CSVs are from `ai_workshop.as1056.larkmoor_data`. Document 08 has no text layer and was read from its page image. The calendar rule is that a week counts in the month, quarter and year of its Monday.

## Every figure in the documents matches the data

| Document | Figure | Document | Data |
|---|---|---|---|
| 01 p1 | FY2025 net revenue, total | $40,868,028 | $40,868,028 |
| 01 p1 | FY2025 North / South / West | $13,157,642 / $15,697,931 / $12,012,455 | same |
| 01 p1 | Products on 1 January 2026 | 39 | 39 (the 40th launched 2 Feb 2026) |
| 05 p1 | Q3 FY2026 net revenue | $11,792,494 | $11,792,494 |
| 05 p1 | Q3 FY2026 units | 2,858,160 | 2,858,160 |
| 05 p1 | Q3 FY2026 and Q3 FY2025, each region | 6 figures | all match |
| 05 p1 | Top 3 products, Q3 FY2026 | Raspberry Lime $592,462; Cold Brew $580,096; Grapefruit $574,295 | same |
| 05 p1 | Promotions live in Q3 FY2026 | 23 | 23 |
| 05 p1 | Promotions starting in Q3 FY2026 that broke the policy | 5 | 5 (see below) |
| 05 p1 | Barbecue Protein Puffs units, Q3 FY2026 | 86,147 | 86,147 |
| 06 p1 | FY2025 Snacks net revenue by region | $4,369,047 / $5,315,023 / $3,963,116 | same |
| 06 p1 | FY2025 units, Snacks / Beverages | 3,809,665 / 2,945,310 | same |
| 06 p1 | Barbecue Protein Puffs: pack, price, launch | 85 g, $3.49, 2 Feb 2026 | same |

There are no discrepancies in this data. The discrepancy rule from round 1 stays in case a question touches a figure we haven't checked, but nothing here triggers it.

## Policy rules

**Trade promotion policy (02 p2):**
- Maximum discount by category: Snacks 25%, Beverages 20%, Breakfast 15%, Sauces & Spreads 20%.
- A promotion may last at most 4 weeks (28 days).
- A product can have only one promotion at a time in a region.
- Promotions must be requested at least 6 weeks before they start.
- §3.5 names discount and duration as breaches, and allows no exceptions.
- §4: a breach is reported in the quarter the promotion starts.

What the data shows:
- All 134 promotions run Monday to Sunday.
- No promotion overlaps another on the same product in the same region.
- The 6-week request rule can't be checked, because the data has no request dates.

Breaches by the quarter the promotion started: Q4 FY2025: 1, Q2 FY2026: 2, Q3 FY2026: 5. The Q3 count matches document 05's audit.

| Started | Promotion | Product, region | Rule broken |
|---|---|---|---|
| Q2 FY2026 | PR-2026-022 | Brookfizz Ginger Ale, North | Discount 25% > Beverages maximum 20% |
| Q2 FY2026 | PR-2026-028 | Morrowgrain Oat and Raisin Bars, South | Duration 42 days > 28 |
| Q3 FY2026 | PR-2026-043 | Puffwick Sweet and Salty Popcorn, West | Discount 30% > Snacks maximum 25% |
| Q3 FY2026 | PR-2026-044 | Kettlebright Lentil Crisps, North | Duration 42 days > 28 |
| Q3 FY2026 | PR-2026-049 | Morrowgrain Berry Granola, North | Discount 20% > Breakfast maximum 15% |
| Q3 FY2026 | PR-2026-055 | Leafmoor Peach Iced Tea, West | Duration 35 days > 28 |
| Q3 FY2026 | PR-2026-057 | Larkmoor Kitchen Arrabbiata Sauce, South | Discount 25% > Sauces & Spreads maximum 20% |

**Pricing guidelines (03 p1):** list price ceilings per pack are Snacks $5.50, Beverages $6.30, Breakfast $6.00 and Sauces & Spreads $4.50. A product may go above its ceiling only with the CCO's written approval, which is recorded in a pricing approvals register. **We don't have that register.**

| Product | List price | Ceiling |
|---|---|---|
| Kettlebright Sea Salt Kettle Chips Family Pack (300 g) | $5.99 | $5.50 |
| Leafmoor Cold Brew Coffee (4 x 250 ml) | $6.49 | $6.30 |
| Morrowgrain High Protein Muesli (600 g) | $6.29 | $6.00 |
| Larkmoor Kitchen Basil Pesto (190 g) | $4.79 | $4.50 |

The guidelines also say list prices end in .29, .49, .79 or .99. Three don't: Puffwick Sweet and Salty Popcorn ($2.69), Puffwick Chili Lime Rice Crackers ($2.89) and Leafmoor Green Tea with Honey ($3.19).

**Northline agreement (04 p2):**
- Qualifying volume is net revenue for every store Northline supplies, **including the Larkmoor Online orders it fulfils** (§4.1).
- The rate for the tier reached applies to the whole volume (§4.3).
- Tiers: below $1.45M is 0%; $1.45M up to $2.0M is 1.5%; $2.0M up to $2.95M is 2.0%; $2.95M and above is 2.5%.

Northline supplies 10 partner stores plus the North online store (ST-058).

| Quarter | Qualifying volume | Of which online | Rate | Rebate |
|---|---|---|---|---|
| Q2 FY2026 | $2,393,649.38 | $966,619.31 | 2.0% | **$47,872.99** |
| Q3 FY2026 | $2,442,853.53 | $985,779.08 | 2.0% | $48,857.07 |

Leaving out online orders would drop every quarter except Q3 FY2026 to 0%, so §4.1 decides the answer.

**Product catalog (07):** the SKUs, names and pack sizes all match `products.csv`. Five products contain peanuts: LM-SN-08, LM-SN-11, LM-BK-05, LM-SS-04 and LM-SS-05. Their Q2 FY2026 net revenue was **$1,207,292.82**.

## Expected answers to the brief's example questions

| # | Question | Answer | Source |
|---|---|---|---|
| D1 | Maximum discount on a Snacks promotion | 25% | 02 p2 |
| D2 | Shelf life of Puffwick Butter Popcorn | 210 days | 07 p1 |
| D3 | How quickly stores must be told of a Class I recall | Within 4 hours | 08 p1 (scanned) |
| D4 | Purchase driver chosen most often | Taste, 71% | 09 p1 |
| T1 | Net revenue, Q2 FY2026 | $11,562,551.25 | `gold_sales` |
| T2 | Highest-revenue region in FY2025 | South, $15,697,931.17 | `gold_sales` |
| T3 | Kettlebright Sea Salt Kettle Chips 150 g, West, August 2026 | 11,681 units | `gold_sales` |
| T4 | Top 3 products by net revenue, Q1 FY2026 | Kettlebright Sea Salt Family Pack $499,161.37; Leafmoor Cold Brew $404,657.99; Brookfizz Raspberry Lime $393,109.84 | `gold_sales` |
| C1 | Promotions started in Q2 FY2026 that broke the policy | PR-2026-022 (discount) and PR-2026-028 (duration) | 02 p2 and `gold_promotions` |
| C2 | Net revenue from peanut products, Q2 FY2026 | $1,207,292.82 | 07 and `gold_sales` |
| C3 | Products listed above their category's ceiling | The four products above, whose approval can't be checked | 03 p1 and `products` |
| C4 | Northline's volume rebate, Q2 FY2026 | $47,872.99 (2.0% of $2,393,649.38) | 04 p2 and `gold_sales` |
| X1 | Which competitor sells the most kettle chips in the West | Decline: no competitor data | none |

For T3, the calendar rule counts the week of 31 August 2026 in August, even though six of its seven days fall in September. The week of 27 July is not counted in August. That makes T3 a good test of the calendar rule.

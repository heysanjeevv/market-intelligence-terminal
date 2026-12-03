# Smart Money Concepts — detection rules

Implementation: `backend/app/analytics/smc.py`. Notation: bar *i* has open/high/low/close/volume
Oᵢ Hᵢ Lᵢ Cᵢ Vᵢ; ATRᵢ = Wilder ATR(14) using bars ≤ i. Parameters (defaults in `SmcParams`):
L = 3, R = 3, k_disp = 1.0, k_fvg = 0.10, k_eq = 0.10, k_vol = 1.5, k_sr = 0.5.

**Confirmation and non-repainting.** An item is *confirmed* at the close of a specific bar and uses
only bars up to that one. After that, its identity (time, levels, type) never changes. Only its
*status* evolves (fresh → mitigated → invalidated). Items that depend on bars that haven't happened
yet are returned separately as `developing`. `tests/test_analytics.py::test_confirmed_signals_do_not_repaint`
runs the engine on prefixes of a series and checks that every confirmed item reappears unchanged.

| Concept | Rule | Confirmed at |
|---|---|---|
| Swing high at *i* | Hᵢ > max(H_{i−L..i−1}) and Hᵢ ≥ max(H_{i+1..i+R}) | close of bar i+R |
| Swing low at *i* | Lᵢ < min(L_{i−L..i−1}) and Lᵢ ≤ min(L_{i+1..i+R}) | close of bar i+R |
| Developing swing | same left condition, fewer than R bars to the right | never (label `developing`) |
| HH / LH | swing high price > / ≤ previous confirmed swing high | with the swing |
| HL / LL | swing low price > / ≤ previous confirmed swing low | with the swing |
| Active swing | the most recent confirmed swing high (low) not yet broken; usable from bar confirm+1 | — |
| Bullish break at *t* | Cₜ > active swing high price (close-based, wicks don't count) | close of t |
| Bearish break at *t* | Cₜ < active swing low price | close of t |
| BOS | break in the same direction as the current trend state (or the first break, flagged `initial`) | close of t |
| CHoCH | break opposite to the current trend state | close of t |
| Volume confirmation | Vₜ ≥ k_vol × mean(V_{t−20..t−1}); `null` when the instrument has no volume (indices) | close of t |
| Bullish order block | On a bullish break at *t* of swing high at *s*: let m = argmin L over [s, t]. OB candle j = last bearish candle (Cⱼ < Oⱼ) in [m−10, m]. **Requires displacement**: ∃ k ∈ (j, t] with (Cₖ − Oₖ) ≥ k_disp × ATRₖ. Zone = [Lⱼ, Hⱼ]. No displacement, or no bearish candle → no OB. | close of t |
| Bearish order block | mirror: m = argmax H over [s, t], last bullish candle, (Oₖ − Cₖ) ≥ k_disp × ATRₖ, zone [Lⱼ, Hⱼ] | close of t |
| OB mitigated | first later bar whose range enters the zone (bullish: Lₖ ≤ top; bearish: Hₖ ≥ bottom) | — |
| OB invalidated | bullish: Cₖ < bottom; bearish: Cₖ > top | — |
| Bullish FVG at *i* | Lᵢ > H_{i−2} and (Lᵢ − H_{i−2}) ≥ k_fvg × ATRᵢ; zone [H_{i−2}, Lᵢ] | close of i |
| Bearish FVG at *i* | Hᵢ < L_{i−2} and gap ≥ k_fvg × ATRᵢ; zone [Hᵢ, L_{i−2}] | close of i |
| FVG mitigated / filled | touched / fully traded through (bullish: Lₖ ≤ bottom → invalidated) | — |
| Equal highs (lows) | consecutive confirmed swing highs (lows) with \|P₁ − P₂\| ≤ k_eq × ATR; pool level = max (min) | confirmation of the 2nd swing |
| Pool status | `swept` if first breach closes back inside; `taken` if it closes beyond; else `untouched` | — |
| Liquidity sweep | first bar after a swing high's confirmation with Hₖ > P and Cₖ < P (mirror for lows) | close of k |
| Premium / discount | range = latest confirmed swing high and low; EQ = midpoint; price > EQ premium, < EQ discount; outside the range it is labelled as such | — |
| Support / resistance | confirmed swing prices clustered with complete linkage within k_sr × ATR; ≥2 touches; nearest 3 above/below | — |
| Distance | 0 if price inside zone, else (price − nearest boundary)/price × 100, and in ATR units | — |

Each zone carries upper/lower bounds, origin and formation time, originating timeframe, status,
distance, and plain-text confirmation and invalidation conditions.

Known simplifications: the first BOS has no prior trend (flagged `initial`). One OB per candle is
kept (deduplicated). The ATR used for thresholds is the bar's own causal ATR. Results depend on how
much history is loaded before the first swing. This doesn't affect the repaint guarantee for a
fixed starting bar, but different history lengths can yield different early events.

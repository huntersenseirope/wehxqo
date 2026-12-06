//+------------------------------------------------------------------+
//|                                                GigaBTC_v102.mq5  |
//|                                    GigaBTC Quantitative Research |
//|                                              https://gigabtc.app |
//+------------------------------------------------------------------+
#property copyright   "GigaBTC Quantitative Research"
#property link        "https://gigabtc.app"
#property version     "1.02"
#property description "GigaBTC v1.02 - Walk-Forward Structural & Non-Parametric Quantile Bitcoin Forecast"
#property description "Native Component A (damped halving cycles) + Component B (L1 power-law + phase oscillator)."
#property description "Causal [q10, q90] corridor, 1-24M forward fan, EA-ready iCustom buffers. Zero external APIs."

#property indicator_chart_window
#property indicator_buffers 7
#property indicator_plots   7

//--- Plot 0: Ensemble E Median (q50 / Fair Value)
#property indicator_label1  "Ensemble_q50"
#property indicator_type1   DRAW_LINE
#property indicator_color1  clrDarkOrange
#property indicator_style1  STYLE_SOLID
#property indicator_width1  2

//--- Plot 1: Upper Corridor (q90)
#property indicator_label2  "Band_q90"
#property indicator_type2   DRAW_LINE
#property indicator_color2  clrTomato
#property indicator_style2  STYLE_DASH
#property indicator_width2  1

//--- Plot 2: Upper Quartile (q75)
#property indicator_label3  "Band_q75"
#property indicator_type3   DRAW_LINE
#property indicator_color3  clrOrange
#property indicator_style3  STYLE_DOT
#property indicator_width3  1

//--- Plot 3: Lower Quartile (q25)
#property indicator_label4  "Band_q25"
#property indicator_type4   DRAW_LINE
#property indicator_color4  clrMediumSeaGreen
#property indicator_style4  STYLE_DOT
#property indicator_width4  1

//--- Plot 4: Lower Corridor (q10)
#property indicator_label5  "Band_q10"
#property indicator_type5   DRAW_LINE
#property indicator_color5  clrLimeGreen
#property indicator_style5  STYLE_DASH
#property indicator_width5  1

//--- Plot 5: Component A (Damped Halving Cycles)
#property indicator_label6  "Model_A"
#property indicator_type6   DRAW_LINE
#property indicator_color6  clrDodgerBlue
#property indicator_style6  STYLE_SOLID
#property indicator_width6  1

//--- Plot 6: Component B (L1 Power-Law + Phase Oscillator)
#property indicator_label7  "Model_B"
#property indicator_type7   DRAW_LINE
#property indicator_color7  clrMediumOrchid
#property indicator_style7  STYLE_SOLID
#property indicator_width7  1

//--- Release-Synced Model Version (checked by verify_parity.py against model.__version__)
#define MODEL_VERSION "v1.02"

//--- Object prefix for clean OnDeinit cleanup
#define GB_OBJ_PREFIX "GigaBTC_"

//--- Input Parameters
input group "=== GigaBTC Model Parameters ==="
input int              InpEvalHorizon     = 1;                  // Walk-Forward Plot Horizon (months, 1-24)
input int              InpForecastMonths  = 24;                 // Forward Projection Fan (months, 1-24)
input double           InpG4Floor         = 0.244945;           // M2 48M Cycle Growth Floor (g4)
input bool             InpBridgeHistory   = true;               // Bridge 2010-2017 BTC/USD History

input group "=== Display & Visuals ==="
input bool             InpShowComponents  = false;              // Show Component A & Component B Lines
input bool             InpShowForecastFan = true;               // Show 1-24M Forward Forecast Fan
input bool             InpShowHUD         = true;               // Show HUD Info Panel
input ENUM_BASE_CORNER InpHudCorner       = CORNER_RIGHT_UPPER; // HUD Panel Corner

input group "=== Alerts (Once Per Newly Closed Month) ==="
input bool             InpEnableAlerts    = false;              // Enable Terminal Alerts (<q10, <q50, >q90)
input bool             InpPushNotify      = false;              // Enable Mobile Push Notifications

//--- Indicator Plot Buffers (iCustom accessible: 0..6)
double BufEnsembleQ50[];
double BufBandQ90[];
double BufBandQ75[];
double BufBandQ25[];
double BufBandQ10[];
double BufModelA[];
double BufModelB[];

//--- Pre-listing BTC/USD Monthly Reference Closes (2010-07 through 2017-12, 90 months)
//--- Used ONLY for calendar months strictly prior to the broker's first completed MN1 bar.
#define GB_SEED_COUNT 90
const double GB_SEED_CLOSES[GB_SEED_COUNT] =
{
   0.06754579895, 0.06000000000, 0.06190000000, 0.1925000000, 0.2082000000, 0.3000000000,
   0.5251368703,  0.8602209234,  0.7846100000,  3.500000000,  8.721576422,  16.18526278,
   13.37290610,   8.199151764,   5.143685910,   3.265098213,  2.966041546,  4.714306331,
   5.538220296,   4.872748756,   4.889776873,   4.942116810,  5.181639721,  6.680427623,
   9.320998402,   10.10240982,   12.39162247,   11.14607184,  12.58613893,  13.54555244,
   20.51164303,   33.37529394,   93.89923842,   139.1296475,  127.8164889,  89.48090766,
   98.02441993,   128.3779790,   126.0902618,   203.2836499,  1119.296715,  729.5575829,
   803.2375988,   551.2947703,   455.3553541,   448.8757155,  627.8924207,  638.9461140,
   581.9755620,   478.5114255,   389.2640404,   337.1829126,  378.6903971,  320.6622873,
   217.3321560,   254.9484486,   244.7124857,   236.3279760,  229.4505479,  263.8543569,
   284.5973244,   230.6894661,   236.7398480,   314.1195082,  377.3898399,  429.6771534,
   366.3416876,   437.7758726,   415.9568112,   449.9004845,  530.9436928,  674.2848147,
   624.8044871,   572.2727583,   608.8658407,   698.8977280,  742.2044513,  968.9705970,
   968.4991057,   1188.399941,   1081.743531,   1381.956372,  2299.432610,  2452.712064,
   2862.611291,   4740.356218,   4334.544613,   6428.514637,  9996.714972,  13921.48064
};

// >>> GIGABTC_MATH_CORE_BEGIN
// ============================================================================
// Pure Mathematical Core — GigaBTC v1.02
// Self-contained MQL5/C99-compatible walk-forward engine (zero external deps).
// ============================================================================

#define GB_MAX_MONTHS    600
#define GB_MAX_H         240
#define GB_CORR_MAX_H    72
#define GB_MAX_ORIGINS   128
#define GB_MAX_ANCHORS   32
#define GB_GRID_N        25
#define GB_HAL_COUNT     13
#define GB_EPOCH_COUNT   23
#define GB_C_START_IDX   92    // 2018-03 (index relative to 2010-07 = 0)
#define GB_IDX_2018_12   101   // 2018-12
#define GB_IDX_2022_11   148   // 2022-11
#define GB_GENESIS_JDN   2454835 // 2009-01-03

// Deterministic halving schedule (monthly indices relative to 2010-07 = 0)
const int GB_HAL[GB_HAL_COUNT] =
{
   28, 72, 118, 165, 213, 261, 309, 357, 405, 453, 501, 549, 597
};

const int GB_EPOCH_STARTS[GB_EPOCH_COUNT] =
{
   -20, 28, 72, 118, 165, 213, 261, 309, 357, 405, 453, 501, 549, 597,
   645, 693, 741, 789, 837, 885, 933, 981, 1029
};

//--- Calendar & Genesis Helpers
int GB_JDN(int y, int m, int d)
{
   int a  = (14 - m) / 12;
   int yy = y + 4800 - a;
   int mm = m + 12 * a - 3;
   return d + (153 * mm + 2) / 5 + 365 * yy + yy / 4 - yy / 100 + yy / 400 - 32045;
}

int GB_MonthEndDay(int y, int m)
{
   bool leap = ((y % 4 == 0) && (y % 100 != 0)) || (y % 400 == 0);
   if(m == 2) return leap ? 29 : 28;
   if(m == 4 || m == 6 || m == 9 || m == 11) return 30;
   return 31;
}

double GB_LogDaysMonthEnd(int y, int m)
{
   int d = GB_MonthEndDay(y, m);
   return MathLog((double)(GB_JDN(y, m, d) - GB_GENESIS_JDN));
}

void GB_IndexToYM(int idx, int &outYM[])
{
   int tot = 2010 * 12 + 6 + idx; // 2010-07 = 0
   outYM[0] = tot / 12;
   outYM[1] = tot - outYM[0] * 12 + 1;
}

int GB_YMToIndex(int y, int m)
{
   return (y - 2010) * 12 + (m - 7);
}

void GB_EpochPhase(int t, int &outEP[])
{
   int k = 0;
   for(int i = 0; i < GB_EPOCH_COUNT; i++)
   {
      if(GB_EPOCH_STARTS[i] <= t)
         k = i;
      else
         break;
   }
   outEP[0] = k;
   outEP[1] = t - GB_EPOCH_STARTS[k];
}

//--- Banker's rounding (round-half-to-even, matching Python round())
int GB_RoundHalfEven(double x)
{
   double fl   = MathFloor(x);
   double diff = x - fl;
   int    ifl  = (int)fl;
   if(diff > 0.5) return ifl + 1;
   if(diff < 0.5) return ifl;
   return ((ifl % 2) == 0) ? ifl : (ifl + 1);
}

//--- Non-recursive Shell sort (O(n log n), zero recursion stack risk)
void GB_SortDoubles(double &arr[], int n)
{
   int gap = 1;
   while(gap < n / 3)
      gap = gap * 3 + 1;
   while(gap >= 1)
   {
      for(int i = gap; i < n; i++)
      {
         double key = arr[i];
         int j = i;
         while(j >= gap && arr[j - gap] > key)
         {
            arr[j] = arr[j - gap];
            j -= gap;
         }
         arr[j] = key;
      }
      gap /= 3;
   }
}

//--- Linear-interpolated quantile (matches numpy.quantile default method="linear")
double GB_QuantileSorted(const double &sorted[], int n, double q)
{
   if(n <= 0) return EMPTY_VALUE;
   if(n == 1) return sorted[0];
   double pos  = q * (double)(n - 1);
   int    lo   = (int)MathFloor(pos);
   if(lo < 0) lo = 0;
   int    hi   = (lo + 1 < n) ? (lo + 1) : (n - 1);
   double frac = pos - (double)lo;
   return sorted[lo] * (1.0 - frac) + sorted[hi] * frac;
}

double GB_MedianCopy(const double &vals[], int n, double &work[])
{
   for(int i = 0; i < n; i++) work[i] = vals[i];
   GB_SortDoubles(work, n);
   return GB_QuantileSorted(work, n, 0.5);
}

//--- Slice helpers
int GB_ArgMax(const double &arr[], int a, int b)
{
   int bestIdx = a;
   double bestVal = arr[a];
   for(int i = a + 1; i <= b; i++)
   {
      if(arr[i] > bestVal)
      {
         bestVal = arr[i];
         bestIdx = i;
      }
   }
   return bestIdx;
}

int GB_ArgMin(const double &arr[], int a, int b)
{
   int bestIdx = a;
   double bestVal = arr[a];
   for(int i = a + 1; i <= b; i++)
   {
      if(arr[i] < bestVal)
      {
         bestVal = arr[i];
         bestIdx = i;
      }
   }
   return bestIdx;
}

double GB_MaxSlice(const double &arr[], int a, int b)
{
   double bestVal = arr[a];
   for(int i = a + 1; i <= b; i++)
   {
      if(arr[i] > bestVal) bestVal = arr[i];
   }
   return bestVal;
}

double GB_InterpTemplate(const double &shape[], double tau)
{
   double tc = tau;
   if(tc < 0.0) tc = 0.0;
   if(tc > 1.0) tc = 1.0;
   double pos  = tc * (double)GB_GRID_N;
   int    lo   = (int)MathFloor(pos);
   if(lo > GB_GRID_N) lo = GB_GRID_N;
   int    hi   = (lo + 1 <= GB_GRID_N) ? (lo + 1) : GB_GRID_N;
   double frac = pos - (double)lo;
   return shape[lo] * (1.0 - frac) + shape[hi] * frac;
}

void GB_LegShape(const double &prices[], int nPrices, int a, int b, bool isUp, double &outShape[])
{
   double vals[GB_GRID_N + 1];
   for(int k = 0; k <= GB_GRID_N; k++)
   {
      double f  = (double)a + (double)(b - a) * (double)k / (double)GB_GRID_N;
      int    lo = (int)MathFloor(f);
      int    hi = (lo + 1 < nPrices) ? (lo + 1) : (nPrices - 1);
      double fr = f - (double)lo;
      vals[k]   = MathLog(prices[lo]) * (1.0 - fr) + MathLog(prices[hi]) * fr;
   }
   double denom = isUp ? (vals[GB_GRID_N] - vals[0]) : (vals[0] - vals[GB_GRID_N]);
   for(int k = 0; k <= GB_GRID_N; k++)
   {
      if(isUp)
         outShape[k] = (vals[k] - vals[0]) / denom;
      else
         outShape[k] = (vals[0] - vals[k]) / denom;
   }
}

void GB_SmoothTemplate(const double &inShape[], double &outShape[])
{
   outShape[0]         = 0.0;
   outShape[GB_GRID_N] = 1.0;
   for(int k = 1; k < GB_GRID_N; k++)
   {
      outShape[k] = 0.25 * inShape[k - 1] + 0.50 * inShape[k] + 0.25 * inShape[k + 1];
   }
}

// ============================================================================
// Component A — Anchored Damped Halving-Cycle Estimator
// ============================================================================
void GB_ProjectComponentA(
   const double &prices[],
   const double &logPrices[],
   int           nPrices,
   int           c,
   int           horizon,
   double        g4Val,
   double       &outPath[]
)
{
   for(int h = 0; h < horizon; h++) outPath[h] = EMPTY_VALUE;

   double floorDD = MathLog(1.0 / 0.65);
   double topRatio = 0.70;
   double botRebound = 1.50;

   // 1. Confirmed tops (up to 4 historical halving cycles)
   int    topJ[4];
   int    topIdx[4];
   int    topBot[4];
   bool   topBotOk[4];
   double topU[4];
   double topDd[4];
   int    nTops = 0;

   for(int j = 0; j < 4; j++)
   {
      int h = GB_HAL[j];
      int a = h + 6;
      int b = (h + 24 < c) ? (h + 24) : c;
      if(b <= a) break;
      int t = GB_ArgMax(prices, a, b);
      int cf = -1;
      for(int k = t + 2; k <= c; k++)
      {
         if(prices[k] <= topRatio * prices[t] && GB_MaxSlice(prices, t, k) <= prices[t])
         {
            cf = k;
            break;
         }
      }
      if(cf < 0) break;
      int endChk = (h + 24 < cf) ? (h + 24) : cf;
      if(t != GB_ArgMax(prices, a, endChk)) break;

      topJ[nTops]    = j;
      topIdx[nTops]  = t;
      nTops++;
   }

   if(nTops == 0) return;

   // 2. Pre-2013 cycle 0 (2011 peak-to-trough) for crash depth damping
   int t11 = GB_ArgMax(prices, 6, 14); // 2011-01 .. 2011-09
   int b11 = GB_ArgMin(prices, t11 + 1, GB_HAL[0]);

   double upLegs[8];
   double dnLegs[8];
   int nUp = 0;
   int nDn = 0;
   dnLegs[nDn++] = MathLog(prices[t11] / prices[b11]);

   int prevB = b11;
   for(int i = 0; i < nTops; i++)
   {
      int ti = topIdx[i];
      int nh = GB_HAL[topJ[i] + 1];
      topU[i] = MathLog(prices[ti] / prices[prevB]);
      upLegs[nUp++] = topU[i];

      int endB = (c < nh) ? c : nh;
      int s = GB_ArgMin(prices, ti + 1, endB);
      bool ok = (GB_MaxSlice(prices, s, c) >= botRebound * prices[s]) || (c >= nh);
      topBot[i]   = s;
      topBotOk[i] = ok;
      topDd[i]    = MathLog(prices[ti] / prices[s]);
      if(ok) dnLegs[nDn++] = topDd[i];
      prevB = s;
   }

   // 3. Provisional top if expected top window elapsed without formal confirmation
   bool   hasProv  = false;
   int    provJ    = 0;
   int    provTop  = 0;
   int    provBot  = 0;
   double provU    = 0.0;
   double provDd   = 0.0;

   int jn = nTops;
   if(jn < 4 && nTops > 0 && topBotOk[nTops - 1] && c >= GB_HAL[jn] + 14)
   {
      int a_ = GB_HAL[jn] + 6;
      int b_ = (GB_HAL[jn] + 24 < c) ? (GB_HAL[jn] + 24) : c;
      int t  = GB_ArgMax(prices, a_, b_);
      int lastBot = topBot[nTops - 1];
      if(prices[t] > prices[lastBot])
      {
         hasProv = true;
         provJ   = jn;
         provTop = t;
         provU   = MathLog(prices[t] / prices[lastBot]);
         provBot = (t + 1 <= c) ? GB_ArgMin(prices, t + 1, c) : c;
         provDd  = MathLog(prices[t] / prices[provBot]);
      }
   }

   // 4. Geometric damping ratios
   double dUp = 1.0;
   if(nUp > 1)
   {
      double sumLog = 0.0;
      for(int i = 0; i < nUp - 1; i++) sumLog += MathLog(upLegs[i + 1] / upLegs[i]);
      dUp = MathExp(sumLog / (double)(nUp - 1));
   }

   double dDn = 1.0;
   if(nDn > 1)
   {
      double sumLog = 0.0;
      for(int i = 0; i < nDn - 1; i++) sumLog += MathLog(dnLegs[i + 1] / dnLegs[i]);
      dDn = MathExp(sumLog / (double)(nDn - 1));
   }

   // 5. Median halving offsets (with banker's rounding)
   double offTopVals[8];
   double offBotVals[8];
   double medWork[8];
   int nOffBot = 0;
   for(int i = 0; i < nTops; i++)
   {
      offTopVals[i] = (double)(topIdx[i] - GB_HAL[topJ[i]]);
      if(topBotOk[i])
         offBotVals[nOffBot++] = (double)(topBot[i] - GB_HAL[topJ[i]]);
   }
   double offTop = GB_MedianCopy(offTopVals, nTops, medWork);
   double offBot = (nOffBot > 0) ? GB_MedianCopy(offBotVals, nOffBot, medWork) : 29.0;
   int ot = GB_RoundHalfEven(offTop);
   int ob = GB_RoundHalfEven(offBot);

   // 6. Average & smooth normalized 25-point leg templates
   double suRaw[GB_GRID_N + 1];
   double sdRaw[GB_GRID_N + 1];
   double tmpShape[GB_GRID_N + 1];
   for(int k = 0; k <= GB_GRID_N; k++) { suRaw[k] = 0.0; sdRaw[k] = 0.0; }

   int pb = b11;
   int cntDn = 0;
   for(int i = 0; i < nTops; i++)
   {
      GB_LegShape(prices, nPrices, pb, topIdx[i], true, tmpShape);
      for(int k = 0; k <= GB_GRID_N; k++) suRaw[k] += tmpShape[k] / (double)nTops;
      if(topBotOk[i])
      {
         GB_LegShape(prices, nPrices, topIdx[i], topBot[i], false, tmpShape);
         for(int k = 0; k <= GB_GRID_N; k++) sdRaw[k] += tmpShape[k];
         cntDn++;
      }
      pb = topBot[i];
   }
   if(cntDn > 0)
   {
      for(int k = 0; k <= GB_GRID_N; k++) sdRaw[k] /= (double)cntDn;
   }
   else
   {
      for(int k = 0; k <= GB_GRID_N; k++) sdRaw[k] = (double)k / (double)GB_GRID_N;
   }

   double sUp[GB_GRID_N + 1];
   double sDn[GB_GRID_N + 1];
   GB_SmoothTemplate(suRaw, sUp);
   GB_SmoothTemplate(sdRaw, sDn);

   // 7. Build forward cycle anchors
   int    curJ     = hasProv ? provJ   : topJ[nTops - 1];
   int    curTop   = hasProv ? provTop : topIdx[nTops - 1];
   int    curBot   = hasProv ? provBot : topBot[nTops - 1];
   bool   curBotOk = hasProv ? false   : topBotOk[nTops - 1];
   double curU     = hasProv ? provU   : topU[nTops - 1];
   double curDd    = hasProv ? provDd  : topDd[nTops - 1];

   double lt = MathLog(prices[curTop]);
   double lc = logPrices[c];
   int    tb = GB_HAL[curJ] + ob;

   int    ancIdx[GB_MAX_ANCHORS];
   double ancVal[GB_MAX_ANCHORS];
   bool   ancIsUp[GB_MAX_ANCHORS];
   int    ancStart[GB_MAX_ANCHORS];
   int    nAnc = 0;

   double dPrev, uPrev, lastBLv;
   int    lastBIdx;

   if(!curBotOk)
   {
      double dDnPred = curDd;
      if(tb > c)
      {
         double cand = dnLegs[nDn - 1] * dDn;
         if(cand < floorDD) cand = floorDD;
         if(cand > curU)    cand = curU;
         dDnPred = (curDd > cand) ? curDd : cand;
      }
      if(tb < c) tb = c;
      double lb = (tb > c) ? (lt - dDnPred) : (lt - curDd);
      if(tb == c)
      {
         double alt = lt - curDd;
         lb = (lc < alt) ? lc : alt;
      }
      ancIdx[nAnc]   = tb;
      ancVal[nAnc]   = lb;
      ancIsUp[nAnc]  = false;
      ancStart[nAnc] = curTop;
      nAnc++;

      dPrev    = lt - lb;
      uPrev    = curU;
      lastBIdx = tb;
      lastBLv  = lb;
   }
   else
   {
      dPrev    = curDd;
      uPrev    = curU;
      lastBIdx = curBot;
      lastBLv  = MathLog(prices[curBot]);
   }

   int jj = curJ + 1;
   double prevTopLv = MathLog(prices[curTop]);

   while(jj < GB_HAL_COUNT && nAnc + 2 <= GB_MAX_ANCHORS)
   {
      double uJ = uPrev * dUp;
      int tt = GB_HAL[jj] + ot;
      double c1 = lastBLv + uJ;
      double c2 = prevTopLv + g4Val;
      double c3 = lastBLv + g4Val + floorDD;
      double ltop = c1;
      if(c2 > ltop) ltop = c2;
      if(c3 > ltop) ltop = c3;

      if(tt <= c) break;
      int prevAncIdx = (nAnc > 0) ? ancIdx[nAnc - 1] : c;
      if(tt <= prevAncIdx) tt = prevAncIdx + 12;

      ancIdx[nAnc]   = tt;
      ancVal[nAnc]   = ltop;
      ancIsUp[nAnc]  = true;
      ancStart[nAnc] = lastBIdx;
      nAnc++;

      double dCand = dPrev * dDn;
      if(dCand < floorDD) dCand = floorDD;
      double dCap = ltop - (lastBLv + g4Val);
      double dJ   = (dCand < dCap) ? dCand : dCap;

      int tb2 = GB_HAL[jj] + ob;
      if(tb2 < tt + 6) tb2 = tt + 6;
      double lb2 = ltop - dJ;

      ancIdx[nAnc]   = tb2;
      ancVal[nAnc]   = lb2;
      ancIsUp[nAnc]  = false;
      ancStart[nAnc] = tt;
      nAnc++;

      prevTopLv = ltop;
      lastBIdx  = tb2;
      lastBLv   = lb2;
      dPrev     = dJ;
      uPrev     = uJ;
      jj++;
      if(tb2 > c + horizon + 24) break;
   }

   // 8. Interpolate log-price path along smoothed leg templates
   int    prevI = c;
   double prevV = lc;
   for(int n = 0; n < nAnc; n++)
   {
      int    ai   = ancIdx[n];
      double av   = ancVal[n];
      bool   isUp = ancIsUp[n];
      int    st   = ancStart[n];

      double tauC = 0.0;
      double sC   = 0.0;
      if(n == 0)
      {
         int span0 = ai - st;
         if(span0 < 1) span0 = 1;
         tauC = (double)(c - st) / (double)span0;
         sC   = isUp ? GB_InterpTemplate(sUp, tauC) : GB_InterpTemplate(sDn, tauC);
      }

      int span = ai - prevI;
      if(span < 1) span = 1;
      double denomS = 1.0 - sC;
      if(denomS < 1e-9) denomS = 1e-9;

      for(int t = prevI + 1; t <= ai; t++)
      {
         int h = t - c;
         if(h > horizon) break;
         double tau  = tauC + (1.0 - tauC) * (double)(t - prevI) / (double)span;
         double sVal = isUp ? GB_InterpTemplate(sUp, tau) : GB_InterpTemplate(sDn, tau);
         double frac = (sVal - sC) / denomS;
         outPath[h - 1] = prevV + (av - prevV) * frac;
      }
      prevI = ai;
      prevV = av;
      if(ai - c >= horizon) break;
   }
}

// ============================================================================
// Component B — L1 Median Power-Law + Damped 48M Epoch-Phase Oscillator
// ============================================================================
double GB_L1Loss(const double &x[], const double &y[], int n, double b, double &rWork[], double &outA[])
{
   for(int i = 0; i < n; i++) rWork[i] = y[i] - b * x[i];
   GB_SortDoubles(rWork, n);
   double a = GB_QuantileSorted(rWork, n, 0.5);
   double loss = 0.0;
   for(int i = 0; i < n; i++) loss += MathAbs(rWork[i] - a);
   outA[0] = a;
   return loss;
}

void GB_FitL1Line(const double &x[], const double &y[], int n, double &outAB[])
{
   // OLS slope for search bracket
   double sx = 0.0, sy = 0.0;
   for(int i = 0; i < n; i++) { sx += x[i]; sy += y[i]; }
   double mx = sx / (double)n;
   double my = sy / (double)n;
   double num = 0.0, den = 0.0;
   for(int i = 0; i < n; i++)
   {
      double dx = x[i] - mx;
      num += dx * (y[i] - my);
      den += dx * dx;
   }
   double bOls = (den > 1e-12) ? (num / den) : 5.0;

   double lo  = bOls - 5.0;
   double hi  = bOls + 5.0;
   double phi = (MathSqrt(5.0) - 1.0) / 2.0;
   double rWork[GB_MAX_MONTHS];
   double tmpA[1];
   tmpA[0] = 0.0;

   for(int it = 0; it < 80; it++)
   {
      double m1 = hi - phi * (hi - lo);
      double m2 = lo + phi * (hi - lo);
      double l1 = GB_L1Loss(x, y, n, m1, rWork, tmpA);
      double l2 = GB_L1Loss(x, y, n, m2, rWork, tmpA);
      if(l1 < l2)
         hi = m2;
      else
         lo = m1;
   }
   outAB[1] = 0.5 * (lo + hi);
   GB_L1Loss(x, y, n, outAB[1], rWork, tmpA);
   outAB[0] = tmpA[0];
}

double GB_InterpPhaseProfile(const int &phases[], const double &vals[], int n, int targetPhase)
{
   if(n <= 0) return 0.0;
   if(targetPhase <= phases[0]) return vals[0];
   if(targetPhase >= phases[n - 1]) return vals[n - 1];
   for(int i = 0; i < n - 1; i++)
   {
      if(phases[i] <= targetPhase && targetPhase <= phases[i + 1])
      {
         int span = phases[i + 1] - phases[i];
         if(span <= 0) return vals[i];
         double frac = (double)(targetPhase - phases[i]) / (double)span;
         return vals[i] * (1.0 - frac) + vals[i + 1] * frac;
      }
   }
   return vals[n - 1];
}

void GB_ProjectComponentB(
   const double &logDays[],
   const double &logPrices[],
   int           c,
   int           horizon,
   double       &outPath[]
)
{
   for(int h = 0; h < horizon; h++) outPath[h] = EMPTY_VALUE;

   int n = c + 1;
   double abOpt[2];
   abOpt[0] = 0.0; abOpt[1] = 0.0;
   GB_FitL1Line(logDays, logPrices, n, abOpt);
   double aOpt = abOpt[0];
   double bOpt = abOpt[1];

   double resid[GB_MAX_MONTHS];
   for(int t = 0; t <= c; t++)
      resid[t] = logPrices[t] - (aOpt + bOpt * logDays[t]);

   int epTmp[2];
   GB_EpochPhase(c, epTmp);
   int curEpoch = epTmp[0];

   // Completed epochs (count >= 24 and e != curEpoch)
   int    compEpochs[16];
   double compAmps[16];
   double compProfs[16 * 48];
   int    nComp = 0;

   int    ePh[64];
   double eV[64];
   double zV[64];

   for(int e = 0; e < curEpoch && nComp < 16; e++)
   {
      int cnt = 0;
      for(int t = 0; t <= c; t++)
      {
         GB_EpochPhase(t, epTmp);
         int ep = epTmp[0];
         int ph = epTmp[1];
         if(ep == e && cnt < 64)
         {
            ePh[cnt] = ph;
            eV[cnt]  = resid[t];
            cnt++;
         }
      }
      if(cnt >= 24)
      {
         double mu = 0.0;
         for(int k = 0; k < cnt; k++) mu += eV[k];
         mu /= (double)cnt;

         double var = 0.0;
         for(int k = 0; k < cnt; k++)
         {
            double d = eV[k] - mu;
            var += d * d;
         }
         double sd = MathSqrt(var / (double)cnt); // population std (ddof=0)
         double denom = (sd > 1e-6) ? sd : 1e-6;
         for(int k = 0; k < cnt; k++) zV[k] = (eV[k] - mu) / denom;

         compEpochs[nComp] = e;
         compAmps[nComp]   = sd;
         int base = nComp * 48;
         for(int p = 0; p < 48; p++)
            compProfs[base + p] = GB_InterpPhaseProfile(ePh, zV, cnt, p);
         nComp++;
      }
   }

   if(nComp == 0) return;

   // Average up to 2 most recent completed epochs
   int startIdx = (nComp > 2) ? (nComp - 2) : 0;
   int usedCnt  = nComp - startIdx;
   double rawShape[48];
   for(int p = 0; p < 48; p++) rawShape[p] = 0.0;
   for(int idx = startIdx; idx < nComp; idx++)
   {
      int base = idx * 48;
      for(int p = 0; p < 48; p++)
         rawShape[p] += compProfs[base + p] / (double)usedCnt;
   }

   // 5-point circular moving average
   double shape[48];
   for(int p = 0; p < 48; p++)
   {
      double s5 = 0.0;
      for(int d = -2; d <= 2; d++)
      {
         int idx = (p + d + 48) % 48;
         s5 += rawShape[idx];
      }
      shape[p] = s5 / 5.0;
   }

   // Geometric damping across completed epochs
   double dmp = 1.0;
   if(nComp > 1)
   {
      double sumLog = 0.0;
      for(int i = 0; i < nComp - 1; i++)
         sumLog += MathLog(compAmps[i + 1] / compAmps[i]);
      dmp = MathExp(sumLog / (double)(nComp - 1));
      if(dmp > 1.0) dmp = 1.0;
   }

   double lastAmp   = compAmps[nComp - 1];
   int    lastEpoch = compEpochs[nComp - 1];

   GB_EpochPhase(c, epTmp);
   int ec = epTmp[0];
   int fc = epTmp[1];
   int fcClamped = (fc < 47) ? fc : 47;
   int expC = (ec > lastEpoch) ? (ec - lastEpoch) : 0;
   double devC   = lastAmp * MathPow(dmp, (double)expC) * shape[fcClamped];
   double offset = resid[c] - devC;

   for(int h = 1; h <= horizon; h++)
   {
      int ymTmp[2];
      GB_IndexToYM(c + h, ymTmp);
      double ld = GB_LogDaysMonthEnd(ymTmp[0], ymTmp[1]);
      double tr = aOpt + bOpt * ld;

      GB_EpochPhase(c + h, epTmp);
      int eh = epTmp[0];
      int fh = epTmp[1];
      int fhClamped = (fh < 47) ? fh : 47;
      int expH = (eh > lastEpoch) ? (eh - lastEpoch) : 0;
      double devH = lastAmp * MathPow(dmp, (double)expH) * shape[fhClamped];

      outPath[h - 1] = tr + devH + offset * MathExp(-(double)h / 24.0);
   }
}

// ============================================================================
// Non-Parametric Corridor Calibration (Causal realtime_band & pooled_corridor)
// ============================================================================
bool GB_RealtimeBand(
   const int    &origC[],
   int           nOrig,
   const double &origPreds[],
   const double &logPrices[],
   int           nPrices,
   int           origin,
   int           horizon,
   double       &errScratch[],
   double       &outQ[]
)
{
   outQ[0] = EMPTY_VALUE;
   outQ[1] = EMPTY_VALUE;
   outQ[2] = EMPTY_VALUE;
   outQ[3] = EMPTY_VALUE;
   if(nOrig <= 0) return false;

   int w = horizon / 6;
   if(w < 2) w = 2;

   int cnt = 0;
   int hLo = (horizon - w > 1) ? (horizon - w) : 1;
   int hHi = (horizon + w < GB_CORR_MAX_H) ? (horizon + w) : GB_CORR_MAX_H;

   for(int oi = 0; oi < nOrig; oi++)
   {
      int c_ = origC[oi];
      int base = oi * GB_CORR_MAX_H;
      for(int hh = hLo; hh <= hHi; hh++)
      {
         int tgt = c_ + hh;
         if(tgt <= origin && tgt < nPrices)
         {
            double pr = origPreds[base + hh - 1];
            if(pr != EMPTY_VALUE)
               errScratch[cnt++] = logPrices[tgt] - pr;
         }
      }
   }

   if(cnt >= 8)
   {
      GB_SortDoubles(errScratch, cnt);
      outQ[0] = GB_QuantileSorted(errScratch, cnt, 0.10);
      outQ[1] = GB_QuantileSorted(errScratch, cnt, 0.25);
      outQ[2] = GB_QuantileSorted(errScratch, cnt, 0.75);
      outQ[3] = GB_QuantileSorted(errScratch, cnt, 0.90);
      return true;
   }

   // Fallback: smaller horizon with sqrt scaling
   for(int hh = horizon - 1; hh >= 1; hh--)
   {
      cnt = 0;
      int gLo = (hh - 2 > 1) ? (hh - 2) : 1;
      int gHi = (hh + 2 < GB_CORR_MAX_H) ? (hh + 2) : GB_CORR_MAX_H;
      for(int oi = 0; oi < nOrig; oi++)
      {
         int c_ = origC[oi];
         int base = oi * GB_CORR_MAX_H;
         for(int g = gLo; g <= gHi; g++)
         {
            int tgt = c_ + g;
            if(tgt <= origin && tgt < nPrices)
            {
               double pr = origPreds[base + g - 1];
               if(pr != EMPTY_VALUE)
                  errScratch[cnt++] = logPrices[tgt] - pr;
            }
         }
      }
      if(cnt >= 8)
      {
         GB_SortDoubles(errScratch, cnt);
         double sc = MathSqrt((double)horizon / (double)hh);
         outQ[0] = GB_QuantileSorted(errScratch, cnt, 0.10) * sc;
         outQ[1] = GB_QuantileSorted(errScratch, cnt, 0.25) * sc;
         outQ[2] = GB_QuantileSorted(errScratch, cnt, 0.75) * sc;
         outQ[3] = GB_QuantileSorted(errScratch, cnt, 0.90) * sc;
         return true;
      }
   }
   return false;
}

void GB_PooledCorridor(
   const int    &origC[],
   int           nOrig,
   const double &origPreds[],
   const double &logPrices[],
   int           nPrices,
   int           origin,
   int           maxH,
   double       &errScratch[],
   double       &outLo[],
   double       &outHi[]
)
{
   for(int k = 0; k < maxH; k++)
   {
      outLo[k] = EMPTY_VALUE;
      outHi[k] = EMPTY_VALUE;
   }
   if(nOrig <= 0) return;

   int lastOkIdx = -1;
   for(int k = 0; k < maxH; k++)
   {
      int h = k + 1;
      if(h > GB_CORR_MAX_H) break;
      int cnt = 0;
      int hLo = (h - 2 > 1) ? (h - 2) : 1;
      int hHi = (h + 2 < GB_CORR_MAX_H) ? (h + 2) : GB_CORR_MAX_H;
      for(int oi = 0; oi < nOrig; oi++)
      {
         int c_ = origC[oi];
         int base = oi * GB_CORR_MAX_H;
         for(int hh = hLo; hh <= hHi; hh++)
         {
            int tgt = c_ + hh;
            if(tgt <= origin && tgt < nPrices)
            {
               double pr = origPreds[base + hh - 1];
               if(pr != EMPTY_VALUE)
                  errScratch[cnt++] = logPrices[tgt] - pr;
            }
         }
      }
      if(cnt >= 8)
      {
         GB_SortDoubles(errScratch, cnt);
         outLo[k] = GB_QuantileSorted(errScratch, cnt, 0.10);
         outHi[k] = GB_QuantileSorted(errScratch, cnt, 0.90);
         lastOkIdx = k;
      }
   }

   if(lastOkIdx < 0) return;

   int hMaxOk = lastOkIdx + 1;
   for(int k = 0; k < maxH; k++)
   {
      if(outLo[k] == EMPTY_VALUE)
      {
         double factor = MathSqrt((double)(k + 1) / (double)hMaxOk);
         if(factor > 1.5) factor = 1.5;
         outLo[k] = outLo[lastOkIdx] * factor;
         outHi[k] = outHi[lastOkIdx] * factor;
      }
   }

   // Monotone cumulative envelope anchored at 0
   double runLo = 0.0;
   double runHi = 0.0;
   for(int k = 0; k < maxH; k++)
   {
      if(outLo[k] < runLo) runLo = outLo[k];
      if(outHi[k] > runHi) runHi = outHi[k];
      outLo[k] = runLo;
      outHi[k] = runHi;
   }
}
// <<< GIGABTC_MATH_CORE_END

// ============================================================================
// Module-Level Walk-Forward Cache (Recomputed Only on New Completed Month)
// ============================================================================
int    g_evalHorizon     = 1;
int    g_forecastMonths  = 24;
int    g_lastComputedIdx = -1;
int    g_lastAlertIdx    = -1;
int    g_nMonths         = 0;

double g_mPrices[GB_MAX_MONTHS];
double g_mLogPrices[GB_MAX_MONTHS];
double g_mLogDays[GB_MAX_MONTHS];

double g_wfA[GB_MAX_MONTHS];
double g_wfB[GB_MAX_MONTHS];
double g_wfE[GB_MAX_MONTHS];
double g_wfQ10[GB_MAX_MONTHS];
double g_wfQ25[GB_MAX_MONTHS];
double g_wfQ75[GB_MAX_MONTHS];
double g_wfQ90[GB_MAX_MONTHS];

double g_fwdE[GB_MAX_H];
double g_fwdLo[GB_MAX_H];
double g_fwdHi[GB_MAX_H];

// Scratch buffers for corridor calibration (kept off stack)
int    g_benchOrigC[GB_MAX_ORIGINS];
double g_benchPreds[GB_MAX_ORIGINS * GB_CORR_MAX_H];
double g_errScratch[GB_MAX_ORIGINS * GB_CORR_MAX_H];

//+------------------------------------------------------------------+
//| Helper: Format USD price with thousands separators               |
//+------------------------------------------------------------------+
string GB_FormatUSD(double v)
{
   if(v == EMPTY_VALUE || !MathIsValidNumber(v) || v <= 0.0)
      return "n/a";
   long iv = (long)MathRound(v);
   string s = IntegerToString(iv);
   int len = StringLen(s);
   string res = "";
   int cnt = 0;
   for(int i = len - 1; i >= 0; i--)
   {
      if(cnt > 0 && (cnt % 3) == 0)
         res = "," + res;
      res = StringSubstr(s, i, 1) + res;
      cnt++;
   }
   return "$" + res;
}

//+------------------------------------------------------------------+
//| Helper: Build UTC/Broker Calendar Month Timestamp                |
//+------------------------------------------------------------------+
datetime GB_MonthIndexToTime(int mIdx)
{
   int ym[2];
   GB_IndexToYM(mIdx, ym);
   MqlDateTime dt;
   dt.year = ym[0];
   dt.mon  = ym[1];
   dt.day  = 1;
   dt.hour = 0;
   dt.min  = 0;
   dt.sec  = 0;
   return StructToTime(dt);
}

//+------------------------------------------------------------------+
//| Helper: Recompute Causal Walk-Forward Table & Forward Fan        |
//+------------------------------------------------------------------+
void GB_RecomputeModel(int lastCompletedIdx)
{
   int nM = lastCompletedIdx + 1;
   g_nMonths = nM;

   int maxClear = GB_MAX_MONTHS;
   for(int i = 0; i < maxClear; i++)
   {
      g_wfA[i]   = EMPTY_VALUE;
      g_wfB[i]   = EMPTY_VALUE;
      g_wfE[i]   = EMPTY_VALUE;
      g_wfQ10[i] = EMPTY_VALUE;
      g_wfQ25[i] = EMPTY_VALUE;
      g_wfQ75[i] = EMPTY_VALUE;
      g_wfQ90[i] = EMPTY_VALUE;
   }
   for(int h = 0; h < GB_MAX_H; h++)
   {
      g_fwdE[h]  = EMPTY_VALUE;
      g_fwdLo[h] = EMPTY_VALUE;
      g_fwdHi[h] = EMPTY_VALUE;
   }

   int nBench = 0;
   double pA[GB_CORR_MAX_H];
   double pB[GB_CORR_MAX_H];
   double pE[GB_CORR_MAX_H];

   for(int c = GB_C_START_IDX; c < nM; c++)
   {
      bool isBench = (((c - GB_C_START_IDX) % 3) == 0) || (c == GB_IDX_2018_12) || (c == GB_IDX_2022_11);
      int runH = (g_evalHorizon > g_forecastMonths) ? g_evalHorizon : g_forecastMonths;
      if(isBench && runH < GB_CORR_MAX_H) runH = GB_CORR_MAX_H;
      if(runH > GB_CORR_MAX_H) runH = GB_CORR_MAX_H;

      GB_ProjectComponentA(g_mPrices, g_mLogPrices, nM, c, runH, InpG4Floor, pA);
      GB_ProjectComponentB(g_mLogDays, g_mLogPrices, c, runH, pB);

      for(int h = 0; h < runH; h++)
      {
         if(pA[h] != EMPTY_VALUE && pB[h] != EMPTY_VALUE)
            pE[h] = 0.5 * (pA[h] + pB[h]);
         else
            pE[h] = EMPTY_VALUE;
      }

      if(isBench && nBench < GB_MAX_ORIGINS)
      {
         g_benchOrigC[nBench] = c;
         int base = nBench * GB_CORR_MAX_H;
         for(int h = 0; h < GB_CORR_MAX_H; h++)
            g_benchPreds[base + h] = (h < runH) ? pE[h] : EMPTY_VALUE;
         nBench++;
      }

      // Store causal forecast made at origin c for target month c + g_evalHorizon
      int tgt = c + g_evalHorizon;
      if(tgt < GB_MAX_MONTHS)
      {
         double logA = pA[g_evalHorizon - 1];
         double logB = pB[g_evalHorizon - 1];
         double logE = pE[g_evalHorizon - 1];
         double bq[4];
         bool hasBand = GB_RealtimeBand(
            g_benchOrigC, nBench, g_benchPreds, g_mLogPrices, nM, c, g_evalHorizon,
            g_errScratch, bq
         );

         g_wfA[tgt] = (logA != EMPTY_VALUE) ? MathExp(logA) : EMPTY_VALUE;
         g_wfB[tgt] = (logB != EMPTY_VALUE) ? MathExp(logB) : EMPTY_VALUE;
         g_wfE[tgt] = (logE != EMPTY_VALUE) ? MathExp(logE) : EMPTY_VALUE;
         if(logE != EMPTY_VALUE && hasBand)
         {
            g_wfQ10[tgt] = MathExp(logE + bq[0]);
            g_wfQ25[tgt] = MathExp(logE + bq[1]);
            g_wfQ75[tgt] = MathExp(logE + bq[2]);
            g_wfQ90[tgt] = MathExp(logE + bq[3]);
         }
      }

      // Cache latest forward projection fan at the most recent completed month
      if(c == nM - 1)
      {
         for(int h = 0; h < g_forecastMonths; h++)
            g_fwdE[h] = pE[h];
         GB_PooledCorridor(
            g_benchOrigC, nBench, g_benchPreds, g_mLogPrices, nM, c, g_forecastMonths,
            g_errScratch, g_fwdLo, g_fwdHi
         );
      }
   }

   g_lastComputedIdx = lastCompletedIdx;
}

//+------------------------------------------------------------------+
//| Helper: Draw Forward 1-24M Forecast Fan (OBJ_TREND)              |
//+------------------------------------------------------------------+
void GB_DrawForecastFan(int lastCompletedIdx)
{
   ObjectsDeleteAll(0, GB_OBJ_PREFIX + "Fwd_");
   if(!InpShowForecastFan || lastCompletedIdx < GB_C_START_IDX) return;

   datetime t0 = GB_MonthIndexToTime(lastCompletedIdx);
   double y0Med = g_mPrices[lastCompletedIdx];
   double y0Lo  = y0Med;
   double y0Hi  = y0Med;

   for(int h = 0; h < g_forecastMonths; h++)
   {
      if(g_fwdE[h] == EMPTY_VALUE) break;
      datetime t1 = GB_MonthIndexToTime(lastCompletedIdx + h + 1);
      double y1Med = MathExp(g_fwdE[h]);

      string nameM = GB_OBJ_PREFIX + "Fwd_Med_" + IntegerToString(h + 1);
      if(ObjectCreate(0, nameM, OBJ_TREND, 0, t0, y0Med, t1, y1Med))
      {
         ObjectSetInteger(0, nameM, OBJPROP_COLOR, clrDarkOrange);
         ObjectSetInteger(0, nameM, OBJPROP_STYLE, STYLE_SOLID);
         ObjectSetInteger(0, nameM, OBJPROP_WIDTH, 2);
         ObjectSetInteger(0, nameM, OBJPROP_RAY_RIGHT, false);
         ObjectSetInteger(0, nameM, OBJPROP_SELECTABLE, false);
         ObjectSetInteger(0, nameM, OBJPROP_HIDDEN, true);
      }

      if(g_fwdLo[h] != EMPTY_VALUE && g_fwdHi[h] != EMPTY_VALUE)
      {
         double y1Lo = MathExp(g_fwdE[h] + g_fwdLo[h]);
         double y1Hi = MathExp(g_fwdE[h] + g_fwdHi[h]);

         string nameLo = GB_OBJ_PREFIX + "Fwd_Q10_" + IntegerToString(h + 1);
         if(ObjectCreate(0, nameLo, OBJ_TREND, 0, t0, y0Lo, t1, y1Lo))
         {
            ObjectSetInteger(0, nameLo, OBJPROP_COLOR, clrLimeGreen);
            ObjectSetInteger(0, nameLo, OBJPROP_STYLE, STYLE_DASH);
            ObjectSetInteger(0, nameLo, OBJPROP_WIDTH, 1);
            ObjectSetInteger(0, nameLo, OBJPROP_RAY_RIGHT, false);
            ObjectSetInteger(0, nameLo, OBJPROP_SELECTABLE, false);
            ObjectSetInteger(0, nameLo, OBJPROP_HIDDEN, true);
         }

         string nameHi = GB_OBJ_PREFIX + "Fwd_Q90_" + IntegerToString(h + 1);
         if(ObjectCreate(0, nameHi, OBJ_TREND, 0, t0, y0Hi, t1, y1Hi))
         {
            ObjectSetInteger(0, nameHi, OBJPROP_COLOR, clrTomato);
            ObjectSetInteger(0, nameHi, OBJPROP_STYLE, STYLE_DASH);
            ObjectSetInteger(0, nameHi, OBJPROP_WIDTH, 1);
            ObjectSetInteger(0, nameHi, OBJPROP_RAY_RIGHT, false);
            ObjectSetInteger(0, nameHi, OBJPROP_SELECTABLE, false);
            ObjectSetInteger(0, nameHi, OBJPROP_HIDDEN, true);
         }

         y0Lo = y1Lo;
         y0Hi = y1Hi;
      }

      t0    = t1;
      y0Med = y1Med;
   }
}

//+------------------------------------------------------------------+
//| Helper: Set or Update HUD Label                                  |
//+------------------------------------------------------------------+
void GB_SetLabel(string name, int xDist, int yDist, string text, color clr, int fontSize, bool isRight)
{
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, InpHudCorner);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, isRight ? ANCHOR_RIGHT_UPPER : ANCHOR_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, xDist);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, yDist);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetString(0, name, OBJPROP_FONT, "Consolas");
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, fontSize);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
}

//+------------------------------------------------------------------+
//| Helper: Draw Clean Top-Right HUD Info Panel                      |
//+------------------------------------------------------------------+
void GB_DrawHUD(double curPrice, int barMonthIdx)
{
   if(!InpShowHUD)
   {
      ObjectsDeleteAll(0, GB_OBJ_PREFIX + "HUD_");
      return;
   }

   int panelW = 290;
   int panelH = 178;
   int marginX = 14;
   int marginY = 24;
   bool isRightCorner = (InpHudCorner == CORNER_RIGHT_UPPER || InpHudCorner == CORNER_RIGHT_LOWER);

   string bgName = GB_OBJ_PREFIX + "HUD_BG";
   if(ObjectFind(0, bgName) < 0)
      ObjectCreate(0, bgName, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, bgName, OBJPROP_CORNER, InpHudCorner);
   ObjectSetInteger(0, bgName, OBJPROP_XDISTANCE, isRightCorner ? (marginX + panelW) : marginX);
   ObjectSetInteger(0, bgName, OBJPROP_YDISTANCE, marginY);
   ObjectSetInteger(0, bgName, OBJPROP_XSIZE, panelW);
   ObjectSetInteger(0, bgName, OBJPROP_YSIZE, panelH);
   ObjectSetInteger(0, bgName, OBJPROP_BGCOLOR, C'19,23,34');
   ObjectSetInteger(0, bgName, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, bgName, OBJPROP_BORDER_COLOR, C'54,58,69');
   ObjectSetInteger(0, bgName, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, bgName, OBJPROP_HIDDEN, true);

   double curFV  = (barMonthIdx >= 0 && barMonthIdx < GB_MAX_MONTHS) ? g_wfE[barMonthIdx]   : EMPTY_VALUE;
   double curQ10 = (barMonthIdx >= 0 && barMonthIdx < GB_MAX_MONTHS) ? g_wfQ10[barMonthIdx] : EMPTY_VALUE;
   double curQ25 = (barMonthIdx >= 0 && barMonthIdx < GB_MAX_MONTHS) ? g_wfQ25[barMonthIdx] : EMPTY_VALUE;
   double curQ75 = (barMonthIdx >= 0 && barMonthIdx < GB_MAX_MONTHS) ? g_wfQ75[barMonthIdx] : EMPTY_VALUE;
   double curQ90 = (barMonthIdx >= 0 && barMonthIdx < GB_MAX_MONTHS) ? g_wfQ90[barMonthIdx] : EMPTY_VALUE;

   // Fallback to latest available causal month if current bar is ahead
   if(curFV == EMPTY_VALUE && g_lastComputedIdx >= GB_C_START_IDX)
   {
      int fb = g_lastComputedIdx + g_evalHorizon;
      if(fb < GB_MAX_MONTHS)
      {
         curFV  = g_wfE[fb];
         curQ10 = g_wfQ10[fb];
         curQ25 = g_wfQ25[fb];
         curQ75 = g_wfQ75[fb];
         curQ90 = g_wfQ90[fb];
      }
   }

   string pctStr = "n/a";
   color  pctClr = clrSilver;
   string zoneStr = "Warming Up";
   color  zoneClr = clrGray;

   if(curFV != EMPTY_VALUE && curFV > 0.0 && curPrice > 0.0)
   {
      double pct = (curPrice / curFV - 1.0) * 100.0;
      pctStr = (pct >= 0.0 ? "+" : "") + DoubleToString(pct, 1) + "%";
      pctClr = (pct <= 0.0) ? clrMediumSeaGreen : clrOrange;

      if(curQ10 != EMPTY_VALUE && curPrice < curQ10)
      {
         zoneStr = "Deep Value (< q10)";
         zoneClr = clrLimeGreen;
      }
      else if(curQ25 != EMPTY_VALUE && curPrice < curQ25)
      {
         zoneStr = "Accumulate (q10-q25)";
         zoneClr = clrMediumSeaGreen;
      }
      else if(curQ75 != EMPTY_VALUE && curPrice <= curQ75)
      {
         zoneStr = "Fair Value (q25-q75)";
         zoneClr = clrDarkOrange;
      }
      else if(curQ90 != EMPTY_VALUE && curPrice <= curQ90)
      {
         zoneStr = "Elevated (q75-q90)";
         zoneClr = clrOrange;
      }
      else if(curQ90 != EMPTY_VALUE && curPrice > curQ90)
      {
         zoneStr = "Overheated (> q90)";
         zoneClr = clrTomato;
      }
      else
      {
         zoneStr = (curPrice <= curFV) ? "Below Fair Value" : "Above Fair Value";
         zoneClr = (curPrice <= curFV) ? clrMediumSeaGreen : clrOrange;
      }
   }

   double fwd12 = (g_forecastMonths >= 12 && g_fwdE[11] != EMPTY_VALUE) ? MathExp(g_fwdE[11]) : EMPTY_VALUE;
   double fwd24 = (g_forecastMonths >= 24 && g_fwdE[23] != EMPTY_VALUE) ? MathExp(g_fwdE[23]) : EMPTY_VALUE;

   int epArr[2];
   GB_EpochPhase((barMonthIdx >= 0) ? barMonthIdx : 0, epArr);
   int ep = epArr[0];
   int ph = epArr[1];

   int xLeft  = isRightCorner ? (marginX + panelW - 10) : (marginX + 10);
   int xRight = isRightCorner ? (marginX + 10)          : (marginX + panelW - 10);
   int y0     = marginY + 10;
   int dy     = 20;

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L0", xLeft,  y0 + 0 * dy, "GigaBTC " + MODEL_VERSION, clrDarkOrange, 10, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R0", xRight, y0 + 0 * dy, "Quantile Forecast",        clrSilver,      9, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L1", xLeft,  y0 + 1 * dy, "Fair Value (q50)", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R1", xRight, y0 + 1 * dy, GB_FormatUSD(curFV), clrWhite, 8, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L2", xLeft,  y0 + 2 * dy, "Price vs Fair Val", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R2", xRight, y0 + 2 * dy, pctStr, pctClr, 8, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L3", xLeft,  y0 + 3 * dy, "Corridor [q10,q90]", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R3", xRight, y0 + 3 * dy, GB_FormatUSD(curQ10) + " - " + GB_FormatUSD(curQ90), clrSilver, 8, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L4", xLeft,  y0 + 4 * dy, "Dynamic DCA Zone", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R4", xRight, y0 + 4 * dy, zoneStr, zoneClr, 8, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L5", xLeft,  y0 + 5 * dy, "+12M Forecast (E)", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R5", xRight, y0 + 5 * dy, GB_FormatUSD(fwd12), clrSilver, 8, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L6", xLeft,  y0 + 6 * dy, "+24M Forecast (E)", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R6", xRight, y0 + 6 * dy, GB_FormatUSD(fwd24), clrSilver, 8, true);

   GB_SetLabel(GB_OBJ_PREFIX + "HUD_L7", xLeft,  y0 + 7 * dy, "Epoch / Phase", clrDarkGray, 8, false);
   GB_SetLabel(GB_OBJ_PREFIX + "HUD_R7", xRight, y0 + 7 * dy, "E" + IntegerToString(ep) + " | Month " + IntegerToString(ph) + "/48", clrSilver, 8, true);
}

//+------------------------------------------------------------------+
//| Helper: Monthly Alerts (Once Per Newly Closed Calendar Month)    |
//+------------------------------------------------------------------+
void GB_CheckMonthlyAlerts(int lastCompletedIdx)
{
   if(!InpEnableAlerts && !InpPushNotify) return;
   if(lastCompletedIdx <= GB_C_START_IDX || lastCompletedIdx == g_lastAlertIdx) return;

   // Initialize without firing historical alerts on first load
   if(g_lastAlertIdx < 0)
   {
      g_lastAlertIdx = lastCompletedIdx;
      return;
   }

   int prevIdx = lastCompletedIdx - 1;
   double cNow  = g_mPrices[lastCompletedIdx];
   double cPrev = g_mPrices[prevIdx];
   double fvNow  = g_wfE[lastCompletedIdx];
   double fvPrev = g_wfE[prevIdx];
   double q10Now  = g_wfQ10[lastCompletedIdx];
   double q10Prev = g_wfQ10[prevIdx];
   double q90Now  = g_wfQ90[lastCompletedIdx];
   double q90Prev = g_wfQ90[prevIdx];

   string msg = "";
   if(q10Now != EMPTY_VALUE && q10Prev != EMPTY_VALUE && cPrev >= q10Prev && cNow < q10Now)
      msg = "GigaBTC " + MODEL_VERSION + " (" + _Symbol + "): Monthly close crossed below q10 Deep Value (" + GB_FormatUSD(q10Now) + ").";
   else if(fvNow != EMPTY_VALUE && fvPrev != EMPTY_VALUE && cPrev >= fvPrev && cNow < fvNow)
      msg = "GigaBTC " + MODEL_VERSION + " (" + _Symbol + "): Monthly close crossed below Fair Value q50 (" + GB_FormatUSD(fvNow) + ").";
   else if(q90Now != EMPTY_VALUE && q90Prev != EMPTY_VALUE && cPrev <= q90Prev && cNow > q90Now)
      msg = "GigaBTC " + MODEL_VERSION + " (" + _Symbol + "): Monthly close crossed above q90 Overheated (" + GB_FormatUSD(q90Now) + ").";

   if(StringLen(msg) > 0)
   {
      if(InpEnableAlerts) Alert(msg);
      if(InpPushNotify)   SendNotification(msg);
   }
   g_lastAlertIdx = lastCompletedIdx;
}

//+------------------------------------------------------------------+
//| Custom indicator initialization function                         |
//+------------------------------------------------------------------+
int OnInit()
{
   g_evalHorizon    = MathMax(1, MathMin(24, InpEvalHorizon));
   g_forecastMonths = MathMax(1, MathMin(24, InpForecastMonths));
   g_lastComputedIdx = -1;
   g_lastAlertIdx    = -1;

   SetIndexBuffer(0, BufEnsembleQ50, INDICATOR_DATA);
   SetIndexBuffer(1, BufBandQ90,     INDICATOR_DATA);
   SetIndexBuffer(2, BufBandQ75,     INDICATOR_DATA);
   SetIndexBuffer(3, BufBandQ25,     INDICATOR_DATA);
   SetIndexBuffer(4, BufBandQ10,     INDICATOR_DATA);
   SetIndexBuffer(5, BufModelA,      INDICATOR_DATA);
   SetIndexBuffer(6, BufModelB,      INDICATOR_DATA);

   ArraySetAsSeries(BufEnsembleQ50, false);
   ArraySetAsSeries(BufBandQ90,     false);
   ArraySetAsSeries(BufBandQ75,     false);
   ArraySetAsSeries(BufBandQ25,     false);
   ArraySetAsSeries(BufBandQ10,     false);
   ArraySetAsSeries(BufModelA,      false);
   ArraySetAsSeries(BufModelB,      false);

   for(int p = 0; p < 7; p++)
      PlotIndexSetDouble(p, PLOT_EMPTY_VALUE, EMPTY_VALUE);

   IndicatorSetString(INDICATOR_SHORTNAME, "GigaBTC " + MODEL_VERSION);
   IndicatorSetInteger(INDICATOR_DIGITS, _Digits);

   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Custom indicator deinitialization function                       |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   ObjectsDeleteAll(0, GB_OBJ_PREFIX);
}

//+------------------------------------------------------------------+
//| Custom indicator iteration function                              |
//+------------------------------------------------------------------+
int OnCalculate(
   const int        rates_total,
   const int        prev_calculated,
   const datetime  &time[],
   const double    &open[],
   const double    &high[],
   const double    &low[],
   const double    &close[],
   const long      &tick_volume[],
   const long      &volume[],
   const int       &spread[]
)
{
   if(rates_total < 2) return(0);

   // 1. Read completed calendar-month closes from PERIOD_MN1 (non-repainting)
   MqlRates mnRates[];
   ArraySetAsSeries(mnRates, false);
   int copied = CopyRates(_Symbol, PERIOD_MN1, 0, GB_MAX_MONTHS, mnRates);
   if(copied < 2)
      return(0); // Wait for broker MN1 history sync

   // Exclude live forming month (last bar in chronological CopyRates)
   int nCompletedBars = copied - 1;

   MqlDateTime dtFirst, dtLast;
   TimeToStruct(mnRates[0].time, dtFirst);
   TimeToStruct(mnRates[nCompletedBars - 1].time, dtLast);

   int firstBrokerIdx = GB_YMToIndex(dtFirst.year, dtFirst.mon);
   int lastBrokerIdx  = GB_YMToIndex(dtLast.year, dtLast.mon);

   if(lastBrokerIdx < GB_C_START_IDX || lastBrokerIdx >= GB_MAX_MONTHS)
      return(rates_total);

   // 2. Recompute walk-forward model only when a new completed month arrives
   bool modelUpdated = false;
   if(lastBrokerIdx != g_lastComputedIdx)
   {
      for(int i = 0; i < GB_MAX_MONTHS; i++) g_mPrices[i] = EMPTY_VALUE;

      // Optional 2010-07..2017-12 reference bridge strictly prior to broker's first MN1 bar
      if(InpBridgeHistory)
      {
         int seedLimit = (firstBrokerIdx < GB_SEED_COUNT) ? firstBrokerIdx : GB_SEED_COUNT;
         for(int i = 0; i < seedLimit; i++)
            g_mPrices[i] = GB_SEED_CLOSES[i];
      }

      // Populate completed broker MN1 closes (always authoritative where available)
      for(int k = 0; k < nCompletedBars; k++)
      {
         MqlDateTime dt;
         TimeToStruct(mnRates[k].time, dt);
         int idx = GB_YMToIndex(dt.year, dt.mon);
         if(idx >= 0 && idx < GB_MAX_MONTHS && mnRates[k].close > 0.0)
            g_mPrices[idx] = mnRates[k].close;
      }

      // Verify contiguous series from 2010-07 (index 0) to lastBrokerIdx;
      // log-linearly bridge any broker history gap (e.g., brokers starting 2018-2020)
      if(g_mPrices[0] == EMPTY_VALUE)
         return(rates_total); // Bridge disabled and broker lacks 2010 history

      int lastValid = 0;
      for(int i = 1; i <= lastBrokerIdx; i++)
      {
         if(g_mPrices[i] != EMPTY_VALUE)
         {
            if(i - lastValid > 1)
            {
               double l0 = MathLog(g_mPrices[lastValid]);
               double l1 = MathLog(g_mPrices[i]);
               int span = i - lastValid;
               for(int j = lastValid + 1; j < i; j++)
                  g_mPrices[j] = MathExp(l0 + (l1 - l0) * (double)(j - lastValid) / (double)span);
            }
            lastValid = i;
         }
      }

      for(int i = 0; i <= lastBrokerIdx; i++)
      {
         int ym[2];
         GB_IndexToYM(i, ym);
         g_mLogPrices[i] = MathLog(g_mPrices[i]);
         g_mLogDays[i]   = GB_LogDaysMonthEnd(ym[0], ym[1]);
      }

      GB_RecomputeModel(lastBrokerIdx);
      GB_DrawForecastFan(lastBrokerIdx);
      GB_CheckMonthlyAlerts(lastBrokerIdx);
      modelUpdated = true;
   }

   // 3. Map causal monthly forecasts onto chart bars (non-repainting across all TFs)
   int startBar = (prev_calculated == 0 || modelUpdated) ? 0 : (prev_calculated - 1);
   if(startBar < 0) startBar = 0;

   for(int i = startBar; i < rates_total; i++)
   {
      MqlDateTime dtBar;
      TimeToStruct(time[i], dtBar);
      int bIdx = GB_YMToIndex(dtBar.year, dtBar.mon);

      if(bIdx >= 0 && bIdx < GB_MAX_MONTHS)
      {
         BufEnsembleQ50[i] = g_wfE[bIdx];
         BufBandQ90[i]     = g_wfQ90[bIdx];
         BufBandQ75[i]     = g_wfQ75[bIdx];
         BufBandQ25[i]     = g_wfQ25[bIdx];
         BufBandQ10[i]     = g_wfQ10[bIdx];
         BufModelA[i]      = InpShowComponents ? g_wfA[bIdx] : EMPTY_VALUE;
         BufModelB[i]      = InpShowComponents ? g_wfB[bIdx] : EMPTY_VALUE;
      }
      else
      {
         BufEnsembleQ50[i] = EMPTY_VALUE;
         BufBandQ90[i]     = EMPTY_VALUE;
         BufBandQ75[i]     = EMPTY_VALUE;
         BufBandQ25[i]     = EMPTY_VALUE;
         BufBandQ10[i]     = EMPTY_VALUE;
         BufModelA[i]      = EMPTY_VALUE;
         BufModelB[i]      = EMPTY_VALUE;
      }
   }

   // 4. Update HUD panel with latest live price
   MqlDateTime dtCur;
   TimeToStruct(time[rates_total - 1], dtCur);
   int curBarIdx = GB_YMToIndex(dtCur.year, dtCur.mon);
   GB_DrawHUD(close[rates_total - 1], curBarIdx);

   return(rates_total);
}
//+------------------------------------------------------------------+

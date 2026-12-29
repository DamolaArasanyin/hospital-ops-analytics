# Hospital operations in plain English

**A 3-minute brief for anyone — no data background needed.**  
Analysis window: **2024-12 to 2026-11** · synthetic dataset, no real patient data.

In two years the hospital handled 31,540 inpatient stays and 34,383 emergency attendances. Here is what that means in plain words.

---

## 6 things that matter

### 1. The hospital ran close to full, and was stretched well past the safe mark in 5 of its 24 months.

On an average day 78 of every 100 staffed beds were occupied, peaking at 92% in August 2026. Above roughly 85% hospitals start postponing planned operations and corridors fill up - that happened repeatedly.

### 2. More people are coming each year, but they are not staying longer - so the pressure is volume, not sicker patients.

The last 12 months brought 16,004 admissions against 14,339 the year before (+12%). Meanwhile the average stay stayed flat at about 4.5 days. Adding beds is not the only lever; speeding up discharge and preventing returns both work.

### 3. A short list of illnesses occupies most of the beds.

Sepsis, unspecified organism alone tied up 8.1% of all bed-days, at roughly 8 days per patient. The top five conditions account for 34% of every night a patient spends in this hospital - a small number of targets for a follow-up clinic.

### 4. Roughly 1 in 7 patients is back in a bed within a month.

14.6% of discharged patients returned within 30 days. It is worst in Nephrology & Dialysis (16.6%) and best in Psychiatry (12.3%). About 2.2% of inpatients died - low enough that it should be tracked unit by unit rather than hospital-wide.

### 5. Casualty is busiest at 18:00, when patients wait about an hour and a half and the least urgent walk out.

2,309 attendances landed in the 18:00 hour across the two years, the busiest of the day. Average wait for a clinician is 91 minutes. The lowest-urgency patients leave unseen most often (about 1 in 9), because they are triaged behind everyone else.

### 6. The biggest money problem is not billing - it is collecting.

The hospital billed ₦30.2bn but collected only about ₦64 of every ₦100. NHIS paid just ₦46 of every ₦100 billed, refused 14% of claims outright and took about 60 days to pay, while self-paying patients settled ₦83 of every ₦100 within 4 days.

---

## What we would do next

**Move staff to the evening, don't just add staff.**  
Shift registrar and nursing hours into the 16:00-20:00 window that carries the 18:00 peak; it is the cheapest way to cut both the wait and the number of people who walk out.

**Create follow-up clinics for the handful of illnesses that fill the beds.**  
A structured clinic for the top five conditions - which hold 34% of bed-days - keeps patients out of beds without buying a single new one.

**Review every patient readmitted within 30 days.**  
Start with the worst-performing unit. Cutting readmissions by two percentage points frees roughly 2,820 bed-days a year - an entire ward's worth of capacity, for free.

**Put one person on NHIS and HMO claims.**  
The gap between what is billed and what is collected is the largest single pot of missing cash in the hospital, and most of it is process, not medicine.

---

## The numbers at a glance

| Question | Answer |
|---|---|
| How many inpatient stays? | 31,540 (from 9,965 different patients) |
| How long does a patient stay? | 4.5 days on average |
| How busy were the beds? | 78% occupied on average |
| How many came back within 30 days? | 14.6 in 100 |
| How many emergency attendances? | 34,383, waiting 91 minutes on average |
| What did it cost patients and insurers? | ₦30.2bn billed, 64% of every ₦100 collected |

---

## The four charts that matter most

![How many patients came each month, and how long they stayed.](figures/fig1_monthly_volume_and_alos.png)

*How many patients came each month, and how long they stayed.*

![When casualty is busy: darker means more arrivals.](figures/fig4_ed_arrivals_heatmap.png)

*When casualty is busy: darker means more arrivals.*

![How full the beds were every day; the dashed line is the 85% danger mark.](figures/fig7_occupancy_trend.png)

*How full the beds were every day; the dashed line is the 85% danger mark.*

![Which illnesses use up the most bed-nights.](figures/fig8_bed_days_by_diagnosis.png)

*Which illnesses use up the most bed-nights.*

---

## If a word looks unfamiliar

- **Admission (inpatient stay)** — A patient kept in a hospital bed overnight or longer. Someone treated and sent home the same day from A&E is an attendance, not an admission.
- **Average length of stay (ALOS)** — How many days, on average, a patient occupies a bed. 4.5 days means the typical patient is in for about four and a half days.
- **Bed-days** — One patient occupying one bed for one night. Ten patient-nights equals ten bed-days. It is the honest way to compare illnesses: two days in intensive care is not the same as two days on a general ward.
- **Occupancy** — The share of available beds that are actually occupied. Hospitals start cancelling planned operations when they run above about 85% for long stretches.
- **30-day readmission** — A patient who comes back into a bed within 30 days of going home. Often a sign that the first discharge was too early or that follow-up failed.
- **Triage level** — How urgent a patient is when they arrive at A&E. Level 1 needs immediate attention; level 5 could safely wait.
- **LWBS (left without being seen)** — Patients who gave up waiting and walked out before a clinician reached them.
- **Case-mix index** — A score for how complex/sick the average patient is. 1.0 is average; higher means a more difficult caseload, which makes raw averages harder to compare.
- **Payer** — Who pays the bill: the government health scheme (NHIS), a private health insurer (HMO), the patient themselves, an employer, or a donor.
- **Collection rate / denial rate** — Of every ₦100 the hospital bills, the collection rate is how much actually arrives as cash. A denial is a claim the payer refuses to pay at all.

---

*Every figure here is computed by the SQL in `sql/analysis/` and regenerated by `python -m src.pipeline`; the full analyst report with all charts and tables is `reports/hospital_ops_report.html` (open it in a browser, or read it here on GitHub as a rendered page — GitHub shows `.html` as source code).*

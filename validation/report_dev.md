# Validation report: dev set (10 filings, prompt v3)

| Field | Stated in filing (label) | Model found it | Exact within 5% | Wrongly reported when absent |
|---|---|---|---|---|
| total_debt | 80% | 8/8 | 100% | 1 |
| floating_debt | 90% | 9/9 | 89% | 0 |
| swap_pay_fixed | 0% | 0/0 | nan% | 0 |
| swap_receive_fixed | 0% | 0/0 | nan% | 0 |
| debt_due_1y | 60% | 6/6 | 67% | 1 |
| sens_100bp | 40% | 4/4 | 100% | 0 |

**Uses rate hedges:** precision 100%, recall 100% (5 filings where both coded)

**Gross floating share:** 7 filings, mean abs error 0.010, within 5pp 86%
**Net floating share:** 7 filings, mean abs error 0.010, within 5pp 86%

## Disagreements

| filing | field | label | model |
|---|---|---|---|
| 0000940942_2018 | total_debt | nan | 233.81 |
| 0000940942_2018 | debt_due_1y | nan | 4.739 |
| 0001590976_2022 | debt_due_1y | 23.1 | 1.563 |
| 0001571996_2016 | floating_debt | 15600.0 | 19100.0 |
| 0001510295_2022 | debt_due_1y | 1446.0 | 1066.0 |
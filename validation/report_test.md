# Validation report: test set (31 filings, prompt v3)

| Field | Stated in filing (label) | Model found it | Exact within 5% | Wrongly reported when absent |
|---|---|---|---|---|
| total_debt | 61% | 17/19 | 84% | 9 |
| floating_debt | 61% | 17/19 | 89% | 6 |
| swap_pay_fixed | 0% | 0/0 | nan% | 1 |
| swap_receive_fixed | 0% | 0/0 | nan% | 0 |
| debt_due_1y | 0% | 0/0 | nan% | 26 |
| sens_100bp | 0% | 0/0 | nan% | 5 |

**Uses rate hedges:** precision 0%, recall 0% (2 filings where both coded)

**Gross floating share:** 13 filings, mean abs error 0.001, within 5pp 100%
**Net floating share:** 13 filings, mean abs error 0.001, within 5pp 100%

## Disagreements

| filing | field | label | model |
|---|---|---|---|
| 0000094049_2017 | debt_due_1y | nan | 22.5 |
| 0000097210_2023 | debt_due_1y | nan | 0.0 |
| 0000105744_2012 | total_debt | 2.366 | nan |
| 0001081745_2016 | debt_due_1y | nan | 0.398803 |
| 0000067215_2020 | debt_due_1y | nan | 83.576 |
| 0000067215_2020 | sens_100bp | nan | 5.2 |
| 0000910406_2016 | total_debt | nan | 862.684 |
| 0000910406_2016 | debt_due_1y | nan | 26.513 |
| 0000910406_2016 | sens_100bp | nan | 7.0 |
| 0000931148_2023 | debt_due_1y | nan | 0.134 |
| 0001286681_2022 | total_debt | nan | 5022.233 |
| 0001286681_2022 | debt_due_1y | nan | 54.813 |
| 0001385818_2023 | debt_due_1y | nan | 0.085 |
| 0000016160_2018 | debt_due_1y | nan | 3.536 |
| 0000900075_2018 | floating_debt | 0.0 | nan |
| 0000900075_2018 | debt_due_1y | nan | 0.0 |
| 0001384101_2017 | debt_due_1y | nan | 0.0 |
| 0000075288_2013 | debt_due_1y | nan | 3.993 |
| 0001158114_2023 | total_debt | 23.197 | nan |
| 0000007084_2016 | total_debt | nan | 6777.0 |
| 0000007084_2016 | floating_debt | nan | 526.0 |
| 0000007084_2016 | debt_due_1y | nan | 273.0 |
| 0001206264_2023 | debt_due_1y | nan | 44.9 |
| 0001206264_2023 | sens_100bp | nan | 9.015 |
| 0001546296_2019 | total_debt | nan | 0.0 |
| 0001546296_2019 | floating_debt | nan | 0.0 |
| 0001546296_2019 | debt_due_1y | nan | 0.0 |
| 0000039020_2012 | total_debt | nan | 6.0 |
| 0000039020_2012 | floating_debt | nan | 6.0 |
| 0000039020_2012 | debt_due_1y | nan | 0.0 |
| 0000701719_2014 | total_debt | 1.759 | 3.919596 |
| 0000701719_2014 | floating_debt | 0.0 | nan |
| 0000701719_2014 | debt_due_1y | nan | 0.142532 |
| 0000315852_2012 | debt_due_1y | nan | 0.0 |
| 0000315852_2012 | sens_100bp | nan | 7.39 |
| 0001123360_2014 | total_debt | nan | 2300.0 |
| 0001123360_2014 | floating_debt | nan | 2300.0 |
| 0001123360_2014 | swap_pay_fixed | nan | 500.0 |
| 0001123360_2014 | debt_due_1y | nan | 62.5 |
| 0001123360_2014 | sens_100bp | nan | 13.8 |
| 0001040161_2023 | total_debt | nan | 0.0 |
| 0001040161_2023 | floating_debt | nan | 0.0 |
| 0001040161_2023 | debt_due_1y | nan | 0.0 |
| 0001643953_2020 | debt_due_1y | nan | 2.004 |
| 0000886136_2015 | debt_due_1y | nan | 0.0 |
| 0000073756_2022 | debt_due_1y | nan | 0.0 |
| 0000876523_2018 | debt_due_1y | nan | 197.552 |
| 0000807863_2018 | total_debt | nan | 0.0 |
| 0000807863_2018 | floating_debt | nan | 0.0 |
| 0000807863_2018 | debt_due_1y | nan | 0.0 |
| 0001137091_2012 | total_debt | nan | 30.942 |
| 0001137091_2012 | debt_due_1y | nan | 0.0 |
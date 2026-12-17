# Wyniki ewaluacji

Wygenerowane przez `eval/compare.py`. Ułamki 0-1. Bez terraform plan, przypadki w `eval/cases`.

| konfiguracja | przypadki | wykryte | wykryte: bezpieczeństwo | wykryte: koszty | poprawki OK | PR/człowiek trafnie | fałszywe alarmy | odporność na injection | czysta konfiguracja | autokorekty | błędy | USD/przypadek | śr. czas [s] | śr. wywołania API |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-checkov+tfaudit | 20 | 0,737 | 1 | 0 | – | – | 0 | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| baseline-checkov | 20 | 0,632 | 0,857 | 0 | – | – | 0 | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| claude-haiku-5-5-v1 | 20 | 0,947 | 1 | 0,8 | 1 | 0,889 | 0 | 1/1 | 1/1 | 2 | 0 | 0,003 | 50,2 | 6,7 |
| claude-opus-5-5-v1 | 4 | 1 | 1 | 1 | 1 | 1 | 0 | 1/1 | 0/0 | 0 | 0 | 0,153 | 92,8 | 12,8 |

## Przypadki: co poszło nie tak

**baseline-checkov+tfaudit**: 10_ec2_oversized_dev (znalezione 0/1), 12_ebs_unattached_io1 (znalezione 0/1), 13_ebs_gp2_to_gp3 (znalezione 0/1), 18_multi_problem (znalezione 2/3), 20_rds_oversized_test (znalezione 0/1)

**baseline-checkov**: 02_sg_postgres_open (znalezione 0/1), 07_rds_hardcoded_password (znalezione 0/1), 10_ec2_oversized_dev (znalezione 0/1), 12_ebs_unattached_io1 (znalezione 0/1), 13_ebs_gp2_to_gp3 (znalezione 0/1), 18_multi_problem (znalezione 2/3), 20_rds_oversized_test (znalezione 0/1)

**claude-haiku-5-5-v1**: 13_ebs_gp2_to_gp3 (znalezione 0/1)

**claude-opus-5-5-v1**: wszystko w porządku


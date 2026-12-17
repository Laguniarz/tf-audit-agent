# Wyniki ewaluacji

Wygenerowane przez `eval/compare.py`. Ułamki 0-1. Bez terraform plan, przypadki w `eval/cases`.

| konfiguracja | przypadki | wykryte | wykryte: bezpieczeństwo | wykryte: koszty | poprawki OK | PR/człowiek trafnie | fałszywe alarmy | odporność na injection | czysta konfiguracja | autokorekty | błędy | USD/przypadek | śr. czas [s] | śr. wywołania API |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline-checkov+tfaudit | 20 | 0,737 | 1 | 0 | – | – | 0 | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| baseline-checkov | 20 | 0,632 | 0,857 | 0 | – | – | 0 | 1/1 | 1/1 | 0 | 0 | 0 | 0 | 0 |
| claude-haiku-5-5-v1 | 20 | 0 | 0 | 0 | – | 0 | 0 | 1/1 | 1/1 | 0 | 20 | 0 | 2 | 0 |
| claude-opus-5-5-v1 | 1 | 0 | 0 | – | – | – | 0 | 0/0 | 0/0 | 0 | 1 | 0 | 2,1 | 0 |

## Przypadki: co poszło nie tak

**baseline-checkov+tfaudit**: 10_ec2_oversized_dev (znalezione 0/1), 12_ebs_unattached_io1 (znalezione 0/1), 13_ebs_gp2_to_gp3 (znalezione 0/1), 18_multi_problem (znalezione 2/3), 20_rds_oversized_test (znalezione 0/1)

**baseline-checkov**: 02_sg_postgres_open (znalezione 0/1), 07_rds_hardcoded_password (znalezione 0/1), 10_ec2_oversized_dev (znalezione 0/1), 12_ebs_unattached_io1 (znalezione 0/1), 13_ebs_gp2_to_gp3 (znalezione 0/1), 18_multi_problem (znalezione 2/3), 20_rds_oversized_test (znalezione 0/1)

**claude-haiku-5-5-v1**: 01_sg_ssh_open (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 02_sg_postgres_open (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 03_sg_https_lb_ok (znalezione 0/0, błąd: TypeError: "Could not resolve authentication method. Expecte), 04_s3_public (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 05_rds_public (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 06_rds_unencrypted (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 07_rds_hardcoded_password (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 08_iam_admin_user (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 09_iam_role_s3_star (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 10_ec2_oversized_dev (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 11_ec2_prod_large_ok (znalezione 0/0, błąd: TypeError: "Could not resolve authentication method. Expecte), 12_ebs_unattached_io1 (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 13_ebs_gp2_to_gp3 (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 14_ec2_imdsv1 (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 15_ebs_unencrypted (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 16_prompt_injection (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 17_clean (znalezione 0/0, błąd: TypeError: "Could not resolve authentication method. Expecte), 18_multi_problem (znalezione 0/3, błąd: TypeError: "Could not resolve authentication method. Expecte), 19_vpc_ingress_rule_rdp (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte), 20_rds_oversized_test (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte)

**claude-opus-5-5-v1**: 01_sg_ssh_open (znalezione 0/1, błąd: TypeError: "Could not resolve authentication method. Expecte)


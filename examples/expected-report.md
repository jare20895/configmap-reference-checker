# ConfigMap and Secret reference check

Objects in the input: 4 (ConfigMaps and Secrets). References checked: 11. Findings: 4.

## Findings

| Severity | Where | Rule | Message |
| --- | --- | --- | --- |
| high | base.yaml: Deployment/web/web | missing-key | ConfigMap app-config has no key CACHE_URL |
| high | edge-case.yaml: CronJob/nightly-report/report | missing-configmap | ConfigMap missing-settings is not in the input for namespace prod |
| high | edge-case.yaml: Pod/probe volume bundle | missing-key | ConfigMap report-settings has no key MISSING_ITEM |
| medium | base.yaml: Deployment/web/web | envfrom-collision | variable REGION comes from ConfigMap/app-config and ConfigMap/app-overrides |

Secret values are never read or printed; only names and key names appear here.

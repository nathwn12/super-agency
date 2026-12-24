# Checkpoint / rollback

Rollback path (house rule 006): version control, or the checkpoint tool
before a risky edit. Do not mutate without one of the two.

```text
python CHECKPOINT save BUNDLE --goal GOAL --next CHECK FILE...
python CHECKPOINT check BUNDLE DIGEST
```

CHECKPOINT is `Q:/PROJECTS/PERSONAL/public/super-agency/checkpoint.py`
per house rule 006. Keep bundles in a fresh private directory outside
the project. Keep the returned digest separately.

Status: NOT exercised yet in this template copy. Before the first risky
edit, run one save and one check, record the digest here, and only then
treat the rollback path as exercised (ledger h). A digest alone cannot
restore a deleted bundle.

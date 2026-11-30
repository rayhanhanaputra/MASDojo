**Full solution.** Your `setup_check.log` ends with a base64 readiness token once
all checks are green. Decode **your** token:

```bash
grep 'readiness token' setup_check.log | awk '{print $NF}' | base64 -d
```

Submit the decoded `MASDOJO{l4b_r34dy_…}` value. It is unique to you, so a
token from anyone else's log won't pass.

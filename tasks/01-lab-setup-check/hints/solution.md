**Full solution.** When the lab launches, the device sends a readiness probe
through your proxy:

```
GET /v1/ready?probe=lab-doctor HTTP/1.1
Host: health.masdojo.test
X-Readiness-Token: <base64>
```

You only see it if adb, the device and the proxy are all working
(`adb logcat -d -s MASDojo-Doctor` points at it). Copy the header value from
**proxy → HTTP history** and decode **your** token:

```bash
echo '<X-Readiness-Token value>' | base64 -d; echo
```

Submit the decoded `MASDOJO{l4b_r34dy_…}` value. It is unique to you, so a
token from anyone else's lab won't pass.

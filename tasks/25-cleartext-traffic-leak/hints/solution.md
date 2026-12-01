**Full solution.** Only `POST http://api.vaultbank.example/v1/login` goes in cleartext (the rest are HTTPS `CONNECT` tunnels the proxy can't read). Its body carries `"password":"<base64>"`:
```bash
echo '<base64>' | base64 -d; echo
```
Submit the `cred_…` value. Seeded per learner. Lesson: cleartext HTTP exposes everything; base64 in the body is not protection.

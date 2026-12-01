**Full solution.** One line in the device log leaks `Authorization: Basic <base64(user:token)>`:
```bash
adb logcat -d | grep -i 'authorization: basic'
echo '<b64>' | base64 -d; echo      # -> user:tok_...
```
Submit the `tok_…` token. Seeded per learner. Lesson: never log Authorization headers; strip HTTP logging interceptors from release builds.

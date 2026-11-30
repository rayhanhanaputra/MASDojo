**Full solution.** `AdminActivity` is exported with a `vaultbank://admin` deep link and no auth or caller check, so any app (or the shell) can open it, skipping login:
```bash
adb shell am start -W -a android.intent.action.VIEW -d vaultbank://admin
```
The admin console shows your `FLAG{exp0rt3d_r34ch3d_...}` on screen. Submit it. Seeded per learner. Fix: don't export internal screens; if a deep link is needed, re-check the session in `onCreate` and treat intent data as untrusted.

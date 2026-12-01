# apps/ - intentionally vulnerable training targets

Each subdirectory is a standalone Gradle Android project whose APK backs one or
more curriculum tasks. **These apps are deliberately insecure**. That is the
point. They contain no real user data and target no real backend.

| App | Package | Backs task | Vulnerability |
|-----|---------|-----------|---------------|
| `vaultbank` | `org.masdojo.vaultbank` | 01-25 and 27-30 | Main all-in-one banking target covering the curriculum |
| `pulse` | `org.masdojo.pulse` | 26 | Companion enrollment app that leaks its telemetry token over HTTP |

`vaultbank` is the main installable target. It bundles the intentionally
vulnerable banking features used throughout the engagement and is published as
`MASDojo.apk`. `pulse` remains separate because task 26 models traffic emitted
by a companion app enrolled against the bank's service.

## Building

You need a JDK 17 and the Android SDK (the runner image already has both). From
the repo root:

```bash
infra/build-apps.sh                 # build VaultBank and Pulse
infra/build-apps.sh pulse           # build the companion app only
infra/build-apps.sh vaultbank       # build the main target -> apps/vaultbank/MASDojo.apk
```

Each app uses the Gradle wrapper if present, otherwise a system `gradle`. The
build script copies the resulting debug APK to the matching task package.

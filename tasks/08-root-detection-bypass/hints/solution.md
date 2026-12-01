**Full solution.**

Submit this Frida script:

```js
Java.perform(function () {
    var RootDetector = Java.use("org.masdojo.vaultbank.RootDetector");
    RootDetector.isCompromised.implementation = function () {
        return false;
    };
});
```

The runner starts `org.masdojo.vaultbank`, opens its device trust screen, and compares two runs. The baseline logs `MASDOJO_DENIED` on the rooted emulator. With the hook active, the same path logs `MASDOJO_UNLOCK:FLAG{r00t_ch3ck_bypass3d}`.

The finding is that a local root verdict is a resilience signal, not an authorization control. A tester who controls the device can replace the decision at runtime. Sensitive server operations must not depend on this client-side boolean.

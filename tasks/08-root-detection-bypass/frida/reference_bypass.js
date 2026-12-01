// Reference solution. Not shown to the learner.
// Forces VaultBank's root verdict to report a clean device.
Java.perform(function () {
    var RootDetector = Java.use("org.masdojo.vaultbank.RootDetector");
    RootDetector.isCompromised.implementation = function () {
        send("hook fired: isCompromised forced to false");
        return false;
    };
});

**Full solution.** The archive is an Android backup: header + zlib(tar). Pull it and unpack all layers:
```bash
adb pull /sdcard/Download/vaultbank.ab .
xxd vaultbank.ab | head -2        # ANDROID BACKUP / 5 / 1 / none
dd if=vaultbank.ab bs=24 skip=1 | python3 -c "import sys,zlib; sys.stdout.buffer.write(zlib.decompress(sys.stdin.buffer.read()))" | tar xvf -
cat apps/org.masdojo.vaultbank/f/notes.txt   # note#2: recovery phrase -> rec_...
```
Submit the `rec_…` recovery key. Seeded per learner. (Real flow: `adb backup -f b.ab <pkg>` on the device, then the same unpacking, or `abe unpack`. Fix: `allowBackup="false"` or backup rules that exclude secrets.)

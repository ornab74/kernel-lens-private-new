# F2FS needed a runtime checksum provider

The first F2FS startup loaded all statically declared dependencies but the mount failed before any workload ran. The driver requested the CRC32 checksum implementation by name at mount time. The diskless guest had no automatic module loading service. The [serial output](serial.txt) and [driver list](inputs.json) retain that failure.

The guest builder now verifies and explicitly loads `crypto/crc32_generic.ko` before `fs/f2fs/f2fs.ko`. Both files belong to the same measured kernel build. The new trial uses the original filesystem image, guest commands and checks. This change concerns the guest fixture. It has no kernel performance label. Compare the [new driver list](../../logs/storage/broadbase/f2fs/inputs.json) and [new run](../../logs/storage/broadbase/f2fs/serial.txt).

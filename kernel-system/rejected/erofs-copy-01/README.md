# Creating a fresh repository after a read-only import

The read-only EROFS volume passed the 346 content checks. The first copy to the guest's working directory also preserved the source image's numeric ownership. Git correctly rejected that working tree because its owner differed from the user creating the repository. No performance result uses this run.

For read-only filesystems, the builder now copies files with `cp -a --no-preserve=ownership` so the new working directory belongs to its creator in the guest. The original mount stays read-only. Git's ownership check remains enabled. No global Git settings change. Read [the original failure](serial.txt) and [the replay](../../logs/storage/broadbase/erofs/serial.txt).

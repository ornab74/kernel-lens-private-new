# Why the first wide boot was rejected

The first x86-64 training kernel enabled the Linux Open Firmware device-tree test. In the normal headless PC environment, its PCI test could not find the expected test device. The kernel printed a warning and the test reported 379 passes and one failure. See [the original serial output](no-device.txt) and [the rejected identity](build.json). The failed image is excluded from the catalog, learning and all performance comparisons. Its digest remains here for provenance.

A virtual PCI device on its own exposed another requirement. The test expects a corresponding node in the guest's live device tree. The PC experiments with the device and different descriptions still failed. Their serial logs and output from Linux's auxiliary message checker are retained. The independent attempts under `arm64/` isolate the fixture requirement.

## Reproducing the diagnostic on Arm64

The exact same Arm64 kernel and QEMU virtual PCI endpoint ran twice. The first boot used QEMU's generic device tree. The second applied [one overlay](arm64/pcitest.dtso) to the board description before boot. This changed only the hardware description supplied to the guest.

| Boot | Device-tree passes | Device-tree failures | Other KUnit passes | Auxiliary messages missing | Missing start markers |
|---|---:|---:|---:|---:|---:|
| [Generic](arm64/generic.txt) | 380 | 3 | 93 | 5 | 4 |
| [Described endpoint](arm64/described.txt) | 388 | 0 | 93 | 5 | 4 |

Some checks run only after a device node is present. The in-kernel totals differ for that reason. The [generic](arm64/generic-summary.txt) and [described](arm64/described-summary.txt) message checks both flagged issues. These include different I²C bus numbering, a numeric error code, and unmatched trace or overlay diagnostic markers. The result is limited to the endpoint checks. The complete diagnostic transcript does **not** meet all the auxiliary script's expectations.

Use the same Linux 6.12.123 sources, GCC 14.2 aarch64-linux-gnu toolchain, binutils 2.44, QEMU 10.0.13 system emulation and the usual kernel build prerequisites. The kernel uses an independent minimal Arm64 configuration without debug info. Its [image hash](arm64/Image.sha256) identifies the binaries used for both boots. Use dedicated, empty build and output locations.

```sh
bash arm64/replay.sh /path/to/linux-6.12.123 /tmp/arm64-of-objects /tmp/arm64-of-output
```

The script reproduces the expected failure as a control. It prints the auxiliary counts so that a match to the in-kernel totals cannot conceal them. It uses a diskless VM with networking disabled. It does not change the running kernel.

## Which wide configurations were accepted

The independent PC boot test was excluded by switching off `CONFIG_OF_UNITTEST`. The ordinary Kbuild job using the earlier settings had already started. The build guard rejected its configuration when linking finished. [The guard output](ordinary-guard.log), [link log](ordinary-build.log), hashes and module order identify that run. The final ordinary build used the finalized Kconfig and a clean set of current command records. No pilot measurements were relabeled as final measurements.

The accepted wide counter pilot retained the IOMMU diagnostics. The final counter and performance configurations remove those settings as recorded in [the diagnostic comparison](../../results/broadcov/diagnostics.json). All measured boots keep the same strict failure checks. The ancillary Arm64 boots supply fixture evidence only and do not enter any performance aggregate.

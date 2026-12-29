"""Create an invoice regression contract and its fixed reference before a draft runs."""
import argparse
import base64
from pathlib import Path
import zlib
import numpy as np

from generator import old_data, training_data, fit, propose, seed, save, hit, check_target, load, bag, INPUT
from layout import Reference, measurements, digest

PROPERTY = "full invoice total at the fixed origin, exact 200x40 alpha image"


def old_claims_with_test(amount):
    """Necessary condition only. Previous cases require a specific amount by name."""
    old = load(INPUT / "waiting.json")
    keys = {key for key, a in old["exact_amounts"].items() if a == amount}
    return sum(n for mask,n in old["counts_by_required_set"].items() if keys.intersection(mask))


def create(profile, request=None, replicate=0, manual=None, after=()):
    if not 0 <= profile < 24 or replicate < 0:
        raise ValueError("Invalid profile, request or replicate")
    if request is not None:
        if not 0 <= request < 12 or manual is not None:
            raise ValueError("Specify one valid target")
        meta, pairs, goals, seen = old_data()
        target, stream = goals[profile, request], request
    else:
        meta, pairs, seen = training_data()
        if manual is None:
            target, stream = np.median(pairs[profile], axis=0), 48
        else:
            target, stream = check_target(manual), 0
    for a in after:
        seen.add(bag(a))
    model = fit(meta["training_amounts"], pairs[profile])
    proposals = propose(model, model.condition(target), target, seed(profile, stream, replicate),
                        seen, limit=16, trace=True)
    chosen = proposals[-1]
    result = dict(format_version=1, property=PROPERTY, profile_id=profile,
                  profile=meta["profiles"][profile], target=target.tolist(),
                  seed=[512, profile, stream, replicate],
                  request_id=request,
                  archive_sha256=meta["archive_sha256"], proposals=proposals,
                  reference_renders=0, accepted_prior_cases=0)
    if after:
        result["additional_exclusions"] = sorted({bag(a) for a in after})
    if request is None and manual is None:
        result["target_source"] = "coordinate medians of 36 paired archive fields"
    if not chosen["estimate_in_band"]:
        return {**result, "status": "abstain at predicted layout"}
    # No application version is executed. This reference is independent of the draft.
    ref = Reference()
    amount = chosen["amount"]
    if old_claims_with_test(amount):
        raise ValueError("The proposed test is already present in the original exact suite")
    mask = ref.render(profile, amount)
    observed = measurements(mask)
    result.update(amount=amount, reference_renders=ref.calls, observed=observed.tolist())
    if not hit(observed, target):
        return {**result, "status": "abstain at reference layout"}
    # Freeze the concrete test before running either version.
    result.update(status="ready", cairo=ref.cairo, font_sha256=meta["fonts"][result["profile"]["family"]]["sha256"],
                  expected_alpha_sha256=digest(mask.tobytes()),
                  expected_zlib_base64=base64.b64encode(zlib.compress(mask.tobytes(), 9)).decode("ascii"))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("destination", type=Path)
    p.add_argument("--profile", type=int, default=23, choices=range(24), metavar="0..23")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--request", type=int, choices=range(12), metavar="0..11")
    g.add_argument("--target", type=float, nargs=2, metavar=("EDGE_PX", "INK_PX"))
    g.add_argument("--typical", action="store_true", help="Use the training medians (default)")
    p.add_argument("--replicate", type=int, default=0)
    p.add_argument("--after", action="append", type=Path, default=[],
                   help="Exclude the digits of an earlier generated invoice. Repeat as needed.")
    args = p.parse_args()
    if args.destination.exists():
        p.error("Choose an unused filename to keep existing results frozen")
    c = create(args.profile, args.request, args.replicate, args.target,
               [load(path)["amount"] for path in args.after])
    save(args.destination, c)
    print(c["status"], c.get("amount", ""), c["profile"], "reference renders", c["reference_renders"])
    if c["status"] != "ready":
        raise SystemExit(2)


if __name__ == "__main__":
    main()

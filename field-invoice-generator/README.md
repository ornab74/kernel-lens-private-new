# Generating the next invoice regression test

This is a reproducible study of one layout change in the supplied invoice renderer. A model learns from old rendered totals, then draws a new, well-formed amount one digit at a time. A separate reference defines the expected full label. The output is a frozen regression test with a fixed harness. The proposal step needs no candidate build.

The experiment covers ordinary invoice rendering. It measures how often the new amounts realize a requested layout and whether the known total fits. It has no security verdicts, no arbitrary executable input and no basis for determining whether a vulnerability was fixed.

## Try the generated test

The shortest path uses the single file `examples/typical_invoice_test.py`. It includes a copy of the small C invoice example, the new amount, the font identity, the frozen image and the check. It can be copied out of this folder and uses only the Python standard library plus Linux system dependencies.

```sh
python3 examples/typical_invoice_test.py draft
python3 examples/typical_invoice_test.py revision
```

The first command deliberately exits 1. The 112 px column cuts off 70 alpha pixels from the last digit of $3,260.55. The second command exits 0. The illustrative 128 px revision matches every pixel of this one reference image. The default is the revision. The example uses DejaVu Serif at 24 px, a profile already known to demonstrate the earlier column-width problem. This is a demonstration of a regression check, with no claim of complete layout coverage.

These commands require Python 3, a C11 compiler named cc, Fontconfig with fc-match, libcairo.so.2 (Cairo 1.18.4) and the recorded DejaVu Serif font file. The tests check the actual font digest. The full experiment uses all six families listed in `inputs/archive.json`. A different rasterizer or font needs a reviewed reference for that environment. Byte-level rendering may also vary with other platform settings. Keep originals when moving environments.

## Create a new test while a build is in progress

Run from the unpacked folder. This full demonstration used Linux, Python 3.12.14, NumPy 2.3.5 and the system libraries above. Choose unused output paths. No network is needed after dependencies are present.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 prepare.py my-test.json
python3 export_case.py my-test.json my_test.py
python3 my_test.py revision
```

The default uses the coordinate medians of 36 archived observations from profile 23, DejaVu Serif at 24 px. No sample catalogue of possible new amounts is required. Explicit alternatives follow.

```sh
python3 prepare.py another.json --after my-test.json
python3 prepare.py custom.json --profile 23 --target 119 550
python3 prepare.py archive-example.json --profile 23 --request 0
python3 prepare.py noto-example.json --profile 12 --request 0
python3 verify.py my-test.json revision --record revision-result.json
```

The first alternative excludes the previous composition even if the seed is unchanged. Repeat --after for additional examples. The second asks for a right edge at 119 px and an ink mass of 550 opaque pixel equivalents. The third and fourth take only a requested layout from a held-out archive row. --replicate changes the random stream. --profile corresponds to the zero-based order in the profile list. Records contain per-slot categorical probabilities and each fresh proposal considered. For a small demonstrator this makes it possible to audit every choice.

The case file records an abstention and prepare.py exits 2 when there is no acceptable prediction or the separate reference misses the target. No such record can be exported as a ready test. A completed check returns 0 on agreement or 1 on a pixel difference. Treat setup failures, such as an unavailable font, as an environment issue. Check explicit PASS or FAIL output and the optional result record. The records are local research artifacts. The included hashes detect changed content and are not a signature service.

## How the inverse calculation works

A field in this example is a vector of 17 aggregate output measurements from the old compiled invoice program, paired with the ordinary invoice total that produced it. A font and pixel size define a profile. The old column was 144 px. The application emits a 200 by 40 opacity plane. The generator uses two interpretable coordinates at that profile.

- The right edge is one plus the greatest occupied x coordinate.
- Ink mass is the sum of alpha values divided by 255, in equivalent fully opaque pixels.

The policy asks for the right edge within 1 px and ink mass within 2% of the target. These are example tolerances I selected for this study. Passing them gives us an appropriate input. It does not decide whether the revised layout is correct.

For each profile, fit a ridge model to the first 36 amount and field pairs. A row contains counts for each of the ten digits and one-hot indicators for the final cent digit. The fixed symbols and punctuation are absorbed by an intercept. The two responses are the right edge and ink mass. The ridge penalty is 0.1, with an unpenalized intercept. The residual covariance uses leave-one-out training errors.

Let the fitted expectation for a new amount x be b plus the sum of its six learned digit effects u(j,d). There are 900,000 ordinary amounts in the grammar from $1,000.00 to $9,999.99. The model fills the final cent first because it influences the right edge, then fills the leading digit and remaining slots. For each legal next digit derive the residual between the target and the known effects, subtracting the mean contribution of the remaining slots. Approximate the remaining uncertainty by the sum of their digit covariances, the training residual covariance and a diagonal term with standard deviations 0.5 px and 1% of the requested mass. Give the digit a probability proportional to exp(-0.5 times its squared Mahalanobis distance). Sample and update the residual.

This is a conditional sampler based on a fitted regression and an approximate Gaussian distribution for unfinished digits. It has a uniform prior on each allowed digit. It never ranks a menu of complete amounts. It considers 59 local digit choices across six draws for each complete proposal. A retry is possible for previous digit compositions or an out-of-band prediction. The first fresh draw is the one-shot policy. The screened policy checks up to 16 fresh draws before abstaining. The freshness filter has its own hard cap of 128 raw strings per fresh draw. The model never sees a draft verdict.

## What makes it a regression test

The separate reference draws the proposed total into a padded, unclipped viewport using the same Cairo and font. The policy is deliberately specific. The complete label must retain its exact glyphs, placement and opacity. The reference verifies that no ink was lost outside the viewport. A successful preflight freezes 8,000 bytes. Verification uses the same literal input and compares every byte, with no regeneration of the expected result.

The reference is independent of the column clipping code and the changing build. It shares the font library and rasterizer, so this design cannot rule out a defect shared by both. An intentional typography or display policy change requires a reviewed expectation. Do not automatically replace the frozen outcome with a new observed result.

In the original archive, $3,260.55 and $3,620.55 have exactly equal values in all 17 summaries while 360 pixels differ. Run `python3 ambiguity.py --typical` to reproduce this. The summaries guide generation. A full assertion must come from a specified property or a trusted reference.

## How this fits the outstanding queue

A report that explicitly requires a particular invoice keeps that requirement. The prior replay had 8,248 waiting questions. The compact record in `inputs/waiting.json` contains 7,748 requiring exact subsets of the four earlier amounts and 500 needing local evidence. A new amount answers none of these exact requirements. The previous count of 8,285 was a rounded average across 64 simulations.

A new generated test is useful when an additional, approved question accepts an example from a specified behavior range. It provides one observation for that scope. It cannot establish that every point in the range works. Preserve mandatory examples and handle any case needing local verification separately. For later builds, keep the input and expected result frozen while the property and environment remain unchanged. Associate each observed pass or failure with that build. The experiment does not infer impact across other applications.

## Evaluation and audit

```sh
python3 -m unittest -v
python3 study.py replay
python3 blind_check.py blind-replay
```

The study and the blinded follow-up use separate output folders. blind_check.py uses the packaged results/extra_goals.csv. It writes proposed.csv before joining identities for evaluation. Both exercises use only synthetic invoice amounts. Check the fixed reference files for exact results. Small numerical differences are possible on other numerical libraries.

- The 24 configurations come from six font families at 18, 20, 22 and 24 px. The split holds out amounts within each profile. All configurations have training data. Training was repeated by profile. There is no claim of generalization to unseen programs or fonts.
- The archived study used 12 withheld targets at each configuration, each with eight random draws. That makes 288 requests and 2,304 trials per method. Targets are two coordinates of the old field. Their original identities are excluded from fitting. A common exclusions file contains unordered digits from prior amounts, including these 12, with no link to a target.
- We then measured 24 new ordinary totals per configuration on the old 144 px build, 576 new goals in 24 application processes. In the main benchmark all policies reject previously used digit compositions, including a per-profile set of those 24 totals. In this version, the first conditional draw met the layout goal in 529 of 576 requests. A uniform draw met 99. Screening led to 574 and 474, respectively. The screening rule was added after examining two early predictions and kept fixed before scoring the new goals.
- The additional blinded check gives the sampler no new amount identities or digit compositions. It uses only the old historical exclusion set, plus the two goals and the profile for each request. It then checks whether the output also uses a different digit multiset from every new source in that profile. The new 576 goals are the same as in the previous paragraph. These are two analyses of the same sample.
- In the blinded check, 527 conditional first proposals met the goal and novelty rule, compared with 99 uniform draws. A control that got the next target in cyclic order achieved 111. Screening improved the conditional result to 572 and the uniform result to 464. Two of the conditional screened outputs missed the layout goal. Two further outputs used the same digits in a different order from a new source. No exact total was repeated in that group.
- The blind screened conditional policy used 576 independent reference draws for the 576 requests. Uniform screening used 482 and abstained 94 times. Abstentions count as misses. The complete benchmark used 13,874 reference renders across all controls and the blinded follow-up used 2,786. The separate median demonstration used one reference per configuration. Verification, automated checks and repeats have their own costs. The benchmarks used zero draft executions. The three saved examples in examples/ were each checked against two compiled variants. No timing or vulnerability coverage is inferred.

## Contents

- generator.py fits the model and draws new amounts. prepare.py creates the reference and proposal record. layout.py implements the unclipped reference and compiles the bundled invoice.c. verify.py checks a frozen test. export_case.py uses check_template.txt to export a single-file test.
- examples/typical.json is the main case. examples/serif.json and examples/noto.json illustrate the held-out request mode. The JSON files for draft and revision bind observed results to the test file and compiled build. examples/typical_by_profile.json shows the 24 median goals and preflight measurements. examples/ambiguity.json and examples/typical_ambiguity.json show two measured pairs with identical summaries.
- inputs/fit.npy and inputs/requests.npy are the relevant portions of the earlier 17-measurement archive. The profile order, source identity, font identities and training strings are in archive.json. audit_amounts.json is reserved for verification. No prior candidate output is supplied to the model.
- results/observations.csv and results/by_profile.csv report the main benchmark. blind/proposed.csv and blind/audit.csv give the follow-up choices and scored outcomes. test_generation.py checks the math, novelty, rejection behavior, archived measurements, aggregate ambiguities and executable tests.

# Preserved inputs

The first collection comes from the final workspace of Trial 11, Host-B ca C. The second comes from Trial 9, Host-B Neon. Each file below matches the archived bytes. The new calculations adapt the local charge-basis diagnostic from Trial 9 and use the conventions and branch tracking of the Trial 11 comparison.

The first collection supplies inputs to calculations 01, 02, 03, 05 and 06. The second supplies an independent check of the 0.50 MHz gap cutoffs at 7.25 and 7.30 GHz. The two older solvers used different charge meshes. Calculations 08 through 15 and 17 use the preserved Hamiltonian and new numerical work. The branch assignments and both basis sweeps were computed for this revision. The table lists only the unchanged source inputs.

| Collection | Local input | SHA-256 |
|---|---|---|
| 2 | [check.h5](sources/check.h5) | 08d259bf5872ec27c8280319e9b20e205509e1d01f704f3104868f632c4a764a |
| 1 | [banded_quantized.py](sources/method/banded_quantized.py) | b4d42ff921232660e3d5eddf3aeadd9bb47d9c33663cbb4413779e342d172e06 |
| 1 | [floquet_bisection.py](sources/method/floquet_bisection.py) | 02e5e13bcc93784e17cacae01de90bab4cbce4140975460cad153de18311f254 |
| 1 | [study01_bare_spectrum_pilot.py](sources/method/study01_bare_spectrum_pilot.py) | 9c9cf69b3113545e23be0804b8a1cf6a4b15e3ad1640a7790419715b02b7e91e |
| 1 | [study02_duffing_vs_cosine.py](sources/method/study02_duffing_vs_cosine.py) | d73b788683877c87998ff6fcf735a0f5e634be09bfedfb4f40dca9f919224401 |
| 1 | [study03_floquet_landscape.py](sources/method/study03_floquet_landscape.py) | 6288d6e060ab9e6e0cf68c0ecac839cd691da19f1cce7afe51aa08acb8f4e789 |
| 1 | [study05_quantized_certification.py](sources/method/study05_quantized_certification.py) | 4038d5b0c868fd03e4fe0a92fbe771ec9dee9eeb599f11d8eec5fa7e154d729d |
| 1 | [study06_mixing_and_compression.py](sources/method/study06_mixing_and_compression.py) | f4a171d862ac6c89693d93562cdabe0f1453d3d6f0cf787ce045e095bf8c6a57 |
| 1 | [transmon_physics.py](sources/method/transmon_physics.py) | 07928832795b0ed12195ff10095fc2d4ae3466544fab2b23d9b84b033222a1af |
| 2 | [quantized_ed_core.py](sources/replica/quantized_ed_core.py) | b80b8b2a20d62fb10974c8be433b9b49f7c416bb46108f08e52d43b43efce3e9 |
| 2 | [study4_quantized_ed_certification.py](sources/replica/study4_quantized_ed_certification.py) | 82b6f3da8d266fe9dc4546bdbb68960caf123d9e67d85f015be600fae78fbc09 |
| 2 | [transmon_core.py](sources/replica/transmon_core.py) | f2dca16534019b73f5f9d728f114e221e155c0a436b8b9aef627968469b701f2 |
| 1 | [study01_bare_spectrum.h5](sources/study01_bare_spectrum.h5) | 45adf0566be0a8be7aff18567ddab2b271aa010d4162b3c5b399de6caff31079 |
| 1 | [study02_duffing_vs_cosine.h5](sources/study02_duffing_vs_cosine.h5) | 7c8bc0a18c49167a4076a08562508b5287585abf27f63e82c5004c5294a04a30 |
| 1 | [study02_summary.json](sources/study02_summary.json) | a50b2f846a9223603d5b23ebf02a86cf01ccaf8f438ff81fcb650c965760f4a3 |
| 1 | [study03_floquet_landscape.h5](sources/study03_floquet_landscape.h5) | b55e276aa0c8f4938cccf13218334cb6ad69dd1fb1f6645de6d6ba0409771570 |
| 1 | [study05_quantized_certification.h5](sources/study05_quantized_certification.h5) | e73da1f41d2c6d4354575cbee1de2480e1b96e5ed49de294503a2180ad5035a4 |
| 1 | [study05_summary.json](sources/study05_summary.json) | 27562f0b16c1e2f56eddd1db52ef49108cec60958c6160617f800f7925efdfa2 |
| 1 | [study06_mixing_compression.h5](sources/study06_mixing_compression.h5) | c73f0e5e782cb213687e01470209a20f18196ef4f18c8eb7505347bb534fd684 |

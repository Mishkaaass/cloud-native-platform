# Actual console capture provenance

These two README previews are derived solely from the real Playwright full-page captures from main commit `ab27ff87e599fd7e0b745f40fbb8e81f58ab5caa`, [Actions run 50808654929](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50808654929), successful **Real Kubernetes acceptance** job, [operator-console-acceptance artifact 17442846280](https://github.com/Mishkaaass/cloud-native-platform/actions/runs/50808654929/artifacts/17442846280).

- Archive SHA-256: `ad6bfbe16f03f1cf33c0500354234eee6fa7274dde622d7e1a34932f70cd8463`
- Receipt source_commit matched the main SHA. All eight operation exit codes were zero, rotation recorded new HTTP 200 and old HTTP 401, and every original PNG SHA-256 matched the receipt. The archive was downloaded and its bytes independently hashed.
- The first GitOps attempt for that main run failed during Argo CD Redis readiness. The captures prove the successful Helm/console job, not the entire release. An independent user-machine review is still a separate gate.

| Preview | Original | Crop rectangle (x0,y0,x1,y1) | Preview dimensions |
| --- | --- | --- | --- |
| console-overview.webp | overview.png (1440 × 2801) | 0,0,1440,1000 | 1200 × 833 |
| console-rotation.webp | secret-rotation.png (1440 × 1848) | 0,720,1440,1740 | 1200 × 850 |

| File | SHA-256 |
| --- | --- |
| overview.png | `b04e75fee0cfb69bb6683c3b3e414cb57d573db727c249fdea200a81e534e418` |
| console-overview.webp | `bf587b389eb757d451ba45bacff0663e017b306ab97086bccf78f5531decb785` |
| secret-rotation.png | `74b5db487aa2d32c2c907bcfc59e6b041afee38786fad9179800be1afa7f87a2` |
| console-rotation.webp | `b64845cbfdef75e08a38f3913b9a164fd1ccfed0505726cfa6215f4e4291cc24` |

The previews were cropped and resized to display legibly in the README, then encoded in WebP (quality 90). No UI elements, values, or status text were synthesized or changed. The original archive retains full-size PNGs and the receipt while available. The screenshots contain only synthetic local-lab identifiers and sanitized output. No raw audit records, credentials, private session URL, or kubeconfig are published here.

# Review upstream updates

[Upstream checks](https://github.com/managementboy/unifi-protect-petlibro/actions/workflows/upstream.yml) runs daily at 03:23 UTC, on pushes to main and on manual dispatch. Pull requests run the build checks. The workflow has read-only repository access. It never deploys to a console, stores binaries or changes the build pin.

## What to check

Open the latest run summary. A failed **review** job means a dependency changed, an advisory needs attention or a lookup failed. The build jobs report independently. Enable failed workflow notifications in your GitHub settings. If the daily run stops appearing, check whether scheduled workflows are enabled and run it manually.

| Source | What triggers review |
| --- | --- |
| [Petlibro go2rtc](https://github.com/tannerln7/go2rtc/releases) | The latest stable release resolves to a different commit than the one in `build.sh`. |
| [Original go2rtc](https://github.com/AlexxIT/go2rtc/releases) | A new stable release may contain fixes the camera fork hasn't picked up. |
| [Original build fork](https://github.com/mkaand/go2rtc) and [Petlibro Local](https://github.com/tannerln7/Petlibro-Home-Assistant) | The default branch changes. These are references. Check for relevant fixes before porting code. |
| [FFmpeg](https://ffmpeg.org/security.html) | The highest stable tag on the prototype's 7.0 line or the latest stable tag changes. Check the version and build options of your own decoder separately. |
| Go modules | Each build runs `govulncheck` on the ARM64 binary. Review changes in the fork's `go.mod` and `go.sum` with each update. |
| GitHub Actions | Dependabot checks pinned actions daily and proposes updates for review. |

The monitor also checks the list of CVE identifiers on the FFmpeg security page and public GitHub security advisories on all five repositories. After review, record the FFmpeg fingerprint or the advisory ID and update time in `watch.py`. A changed advisory triggers another review. Review security fixes immediately, even during the waiting period. A clean run can't rule out unpublished issues or check an installed binary. The reference versions in [watch.py](../maintenance/watch.py) record what maintainers have seen. They don't identify installed software.

## Review a candidate

1. Read the release notes and compare the old and new commits. Keep one upstream update per change. For routine updates, wait seven full days after publication. For urgent security fixes, review the fix and test the specific commit immediately in an isolated environment.
2. Check the exact commit against the original release and confirm it has been available for seven days. The daily job runs the pinned version and flags new releases for review. Select **Run workflow** on main and enter the verified full commit ID. A changed tag requires a fresh review. The **candidate** job requires a descendant of the current pin on the Petlibro branch and unchanged upstream license notices. It adjusts only the commit and the literal app version in the patch. A conflict or failed check needs manual review. Never remove a restriction to make a patch apply.
3. Review the dependency changes and the resulting code. Check the peer restrictions, read-only camera access, fixed snapshot source and disabled command execution. Update `build.sh`, the version lines in `patches/read-only-camera.patch` if needed, the README, installation guide and build evidence. Review reference changes separately. Record the decision before advancing any reference in `maintenance/watch.py`.
4. Run both launcher tests, the monitor tests and the build in a clean environment. A candidate pass doesn't merge anything. Review the pull request and repeat the checks on the final commit.
5. Before changing a console, get the operator's approval. Keep the known working binaries, configuration and hashes private. Use the timed trial in the [gateway](install.md) or [CloudKey](cloudkey.md) guide. Verify discovery, live video, preview images, recording and playback. Restore the previous version if any check fails.

## Run locally

Use an isolated checkout with no device credentials. The metadata check requires Python 3.11 or later and an authenticated GitHub CLI. The build needs the [workstation tools](install.md#2-build-on-a-linux-workstation) and `govulncheck` on your PATH. Run the metadata check separately from builds of code you haven't reviewed.

```bash
python3 maintenance/test_watch.py
python3 maintenance/watch.py
./gateway/test.sh
./cloudkey/test.sh
./maintenance/check.sh
```

To test a reviewed candidate in a disposable environment, pass its full 40-character commit ID to `./maintenance/check.sh`. The script downloads the fork and removes the temporary build when it exits.

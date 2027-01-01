<!--
        ██╗  ██╗██╗  ██╗
        ╚██╗██╔╝╚██╗██╔╝     hi, source reader.
         ╚███╔╝  ╚███╔╝      everything below is redrawn every morning by
         ██╔██╗  ██╔██╗      .github/workflows/refresh.yml. numbers come from
        ██╔╝ ██╗██╔╝ ██╗     the github api, words from profile.json, and the
        ╚═╝  ╚═╝╚═╝  ╚═╝     little car on the track trains itself  (scripts/agent.py).
                             there is one more secret on this page. it isn't in this comment.
-->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/hero-dark.svg">
  <img alt="My laptop sleeps. My work doesn't. The letters MAXX drawn as a red hypercar, parked under a moon." src="./assets/hero-light.svg" width="100%">
</picture>

**find me** &nbsp;→&nbsp; [maxxhaj.github.io](https://maxxhaj.github.io) &nbsp;·&nbsp; [linkedin](https://linkedin.com/in/minhaj0808) &nbsp;·&nbsp; [all repos](https://github.com/maxxhaj?tab=repositories)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/stats-dark.svg">
  <img alt="The odometer: live commit numbers, a heatmap with one dot per day, when I commit, and languages by commits." src="./assets/stats-light.svg" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/agent-dark.svg">
  <img alt="Drunk driver: a tabular Q-learning car that practices a few laps every morning. Today's best run is drawn in red." src="./assets/agent-light.svg" width="100%">
</picture>

<details>
<summary><sub>how does the car learn? (it's real)</sub></summary>

<br>

Every morning a GitHub Action wakes up [`scripts/agent.py`](scripts/agent.py). The car drives 25 practice laps on this month's track with plain tabular Q-learning: −1 per move, −10 for ending up in the grass, +50 at the flag. The road is wet, so 10% of its moves go random and it has to find a line that survives mistakes. Then it drives once with no randomness, and that run is what you see in red.

Its whole brain is a table, saved in [`agent/brain.json`](agent/brain.json). Its diary, one line a day, is [`agent/log.json`](agent/log.json). New month, new track, brain wiped. Nobody helps it.

</details>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/oss-dark.svg">
  <img alt="In other people's engines: pull requests I opened on other people's open-source repos, merged or still open, refreshed every morning." src="./assets/oss-light.svg" width="100%">
</picture>

<!-- oss:start -->
| | pull request | |
| --- | --- | --- |
| `merged` | [l0ng-ai/openidea](https://github.com/l0ng-ai/openidea/pull/16113) | feat(notebook): add Copy Output and Copy Error Output actions |
| `merged` | [sqlfluff/sqlfluff](https://github.com/sqlfluff/sqlfluff/pull/9669) | LT02: Don't indent block comment lines past max_line_length |
| `merged` | [shikijs/shiki](https://github.com/shikijs/shiki/pull/1410) | fix(primitive): apply tokenizeTimeLimit to the retokenization of captures |
| `open` | [henrygd/beszel](https://github.com/henrygd/beszel/pull/3159) | fix(site): replace concatenated chart and alert i18n strings with full phrases |
| `open` | [ray-project/ray](https://github.com/ray-project/ray/pull/69668) | [Data] Forward PyArrow options in read_parquet DataSource V2 |
| `open` | [vllm-project/vllm](https://github.com/vllm-project/vllm/pull/79480) | [Bugfix][Scheduler] Atomically schedule overlapping encoder inputs to prevent deadlock |
| `open` | [the-momentum/open-wearables](https://github.com/the-momentum/open-wearables/pull/2277) | fix(backend): backfill missing zone_offset on event re-import |
| `open` | [rclone/rclone](https://github.com/rclone/rclone/pull/10738) | vfscache: fix files renamed during upload being left at the old name |
<!-- oss:end -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/work-dark.svg">
  <img alt="What I build at 2am: bramble, herd-vm, SpikeDistill-RUL, RegenDyna, ValleyLink and SpryzeX, plus vault-scaffold, Zynk and SkillIssue.ai." src="./assets/work-light.svg" width="100%">
</picture>

| poke around | |
| --- | --- |
| [SpikeDistill-RUL](https://github.com/maxxhaj/SpikeDistill-RUL) | spiking student, BiLSTM teacher, worn-out jet engines |
| [RegenDyna](https://github.com/maxxhaj/RegenDyna) | deep Dyna-Q deciding who brakes: the motor or the pads |
| [ValleyLink](https://github.com/maxxhaj/valleylink-hackathon-2026) | which villages can still reach a hospital after a landslide |
| [SpryzeX](https://github.com/maxxhaj/SpryzeX) | assembler, emulator and a terminal IDE, for fun |
| [vault-scaffold](https://github.com/maxxhaj/vault-scaffold) | Claude Code skill that builds an Obsidian second brain |
| [Zynk](https://github.com/aayan873/Zynk) · [SkillIssue.ai](https://github.com/Saad-Manda/SkillIssue.ai) | team builds: live classrooms, and a mock interviewer you can [try live](https://www.skill-issue.co.in) |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./assets/stack-dark.svg">
  <img alt="My stack printed as a shop receipt (total: 1 sleep schedule), house rules, and what I do off the keyboard." src="./assets/stack-light.svg" width="100%">
</picture>

<details>
<summary><sub>☠ do not open</sub></summary>

<br>

<img src="./assets/pfp.png" width="120" align="left" alt="the maxxhaj logo. it is hiding a message.">

you opened it. ok.

this picture is carrying a message in the lowest bit of its red channel. your eyes can't see it. python can:

```bash
curl -sLO https://raw.githubusercontent.com/maxxhaj/maxxhaj/main/assets/pfp.png
python3 -c "from PIL import Image;p=Image.open('pfp.png').convert('RGB').getdata();b=''.join(str(r&1) for r,g,_ in p);n=int(b[:32],2);print(bytes(int(b[32+i*8:40+i*8],2) for i in range(n)).decode())"
```

<br clear="left">
</details>

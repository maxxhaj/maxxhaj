## My laptop sleeps. My work doesn't.

I'm Max (Md Minhaj Uddin), studying CS at IIT Patna.

My real computer is a box in the cloud where a small crew of AI agents builds, reviews and ships while I'm away. I'm writing the operating system they live in, in Rust. The rest of the time I do machine-learning research on models that sense the world and decide what to do about it.

This page is meant to be read, not skimmed. Five minutes, top to bottom.

<br>

| Systems | Machine learning | Products |
|:--|:--|:--|
| Rust and Linux. The plumbing under agents: sessions, sandboxes, the wiring that lets them work unattended. | Spiking networks, reinforcement learning, satellite imagery. Models that perceive, then act. | Full-stack TypeScript and Python, usually with a team, usually against a deadline. |

<br>

### 01 · herd-vm
**A dev machine run by a crew of AI agents.**

I didn't want my work to stop every time I closed a lid. So my actual machine is a four-core ARM server, and every part of it (services, dashboards, agent sessions, safety rules) is written down as code. If a change isn't in the repo, it didn't happen.

Claude Code builds. Antigravity reads and cross-reviews. Each works in its own git worktree, so they run side by side without stepping on each other. One token-guarded tunnel carries every local web app to my phone, which is where most of my reviewing happens.

```
 the box . ARM64 . always on
+----------------------------------+
| worktree/a    claude  : build    |
| worktree/b    agy     : review   |------ one tunnel ------>  my phone
| worktree/c    agy     : read     |
+----------------------------------+                          laptop: asleep
```
<sub>Linux · systemd · tmux · Bash · Python</sub>

<br>

### 02 · bramble
**The server holds everything. Every screen is just a window onto it.**

bramble is a remote operating system, all in Rust, built for the setup above. `brambled` runs on the server and owns every terminal and agent session, so nothing dies when my connection does.

`brambler`, the desktop client, draws on the GPU and renders only the state the server streams down. Keystrokes are the only thing that goes back up. An Android client and a four-word CLI (`ls`, `new`, `peek`, `attach`) speak the same protocol, so I can pick up any session from any device, mid-sentence.

```
                 +----- brambled -----+
                 |  sh    sh   agent  |
                 +---------+----------+
        state  v           |          ^  keys
       +-------------------+-------------------+
       |                   |                   |
   brambler             android               cli
 (desktop, GPU)                      ls / new / peek / attach
```
<sub>Rust · GPUI · tokio · Android</sub>

<br>

### 03 · [SpikeDistill-RUL](https://github.com/maxxhaj/SpikeDistill-RUL)
**Teaching a brain-like network what a bigger model already knows.**

Jet engines wear out, and guessing how many flights one has left is a classic prediction problem (NASA's C-MAPSS turbofan data). An attention-BiLSTM is good at it, and expensive.

So I distil it into a recurrent *spiking* network, one that computes in sparse, all-or-nothing pulses the way neurons do, which is what low-power neuromorphic chips are built to run. The question I care about is the trade: how much accuracy survives the move from smooth numbers to spikes.

```
teacher  ---------------------------------------------------.
                                                             '-------
                              | distil
                              v
student  |    |      |   |     ||    |   ||  | ||- **Infinito 2k26** · Lead architect of IIT Patna's fest platform: API, auth, payments and registrations, in a TypeScript monorepo.
- **[Zynk](https://github.com/maxxhaj/Zynk)** · Classrooms and live meetings in one realtime app, on a mediasoup video server.
- **[SkillIssue.ai](https://github.com/Saad-Manda/SkillIssue.ai)** · A multi-agent mock interviewer that reads the job description before it reads you.
- **[SpryzeX](https://github.com/maxxhaj/SpryzeX)** · An assembler, an emulator and a terminal IDE for an instruction set I extended.
- **[vault-scaffold](https://github.com/maxxhaj/vault-scaffold)** · A Claude Code skill that interviews you, then builds your second brain in Obsidian.

<br>

### 04 · [RegenDyna](https://github.com/maxxhaj/RegenDyna)
**When an electric car brakes, who does the work: the motor or the pads?**

The motor can brake by turning motion back into battery charge. The friction pads are what actually stop you. Deciding the split, moment by moment, is a control problem, and RegenDyna learns it.

It uses Deep Dyna-Q. The agent builds its own model of the car from Simulink drive-cycle data and rehearses inside that model, so it needs far fewer real trials to get good. Imagine first, then act. Keep that idea in mind; it comes back later.

<sub>Deep RL · Dyna-Q · Simulink · PyTorch</sub>

<br>

### 05 · [ValleyLink](https://github.com/maxxhaj/valleylink-hackathon-2026)
**After the landslide, which villages can still be reached?**

Radar sees through cloud, which matters in a Himalayan monsoon. ValleyLink compares Sentinel-1 radar and Sentinel-2 optical images from before and after an event, finds where the ground changed, and lays that over the road map as it was the day before.

Then it asks the question a rescuer would: which settlements had a route to a town or hospital yesterday, and have none today? It answers in a report, in English or Nepali, that you can question back.

On the Syapru Besi case in Nepal, I checked it afterwards against the official Copernicus emergency maps, which it never saw while running. Its simple optical rule covered **65.5%** of the mapped landslide area.

<sub>Python · remote sensing · OpenStreetMap · multimodal LLMs</sub>

<br>

### 06 · [BusinessIntelligence.ai](https://github.com/maxxhaj/PostMortem)
**Dashboards tell you a number moved. This tells you why.**

It watches business metrics for movement that actually matters, reconciles sources that disagree with each other, and fingerprints the most likely cause. Then the competing explanations are argued against the real data before anything reaches a person, so what you get is a reason and not just an alert. Built for the Accenture Innovation Challenge 2026.

<sub>Python · LLM agents · data pipelines</sub>

<br>

### Also built

| | |
|:--|:--|
| **Infinito 2k26** | Lead architect of IIT Patna's fest platform: API, auth, payments and registrations, in a TypeScript monorepo. |
| **[Zynk](https://github.com/maxxhaj/Zynk)** | Classrooms and live meetings in one realtime app, on a mediasoup video server. |
| **[SkillIssue.ai](https://github.com/Saad-Manda/SkillIssue.ai)** | A multi-agent mock interviewer that reads the job description before it reads you. |
| **[SpryzeX](https://github.com/maxxhaj/SpryzeX)** | An assembler, an emulator and a terminal IDE for an instruction set I extended. |
| **[vault-scaffold](https://github.com/maxxhaj/vault-scaffold)** | A Claude Code skill that interviews you, then builds your second brain in Obsidian. |

<br>

### Where this is going

> Most AI agents today act first and find out later. I want ones that *imagine* first.

An agent like that learns a compact model of how its world behaves, rehearses inside it, and only then touches anything real. That's what world models are about, and JEPA-style latent prediction is the research I keep coming back to.

The thread already runs through everything above. RegenDyna rehearses inside a learned model of the car. SpikeDistill asks how small and sparse a model can get and still be right. And herd-vm is where agents get to act in a real environment, with real guardrails, every day.

<br>

### How I work

1. **Boring tools that work** beat clever ones I'll abandon.
2. **If it isn't in the repo,** it didn't happen.
3. **Agents do the typing.** I do the deciding and the reviewing.
4. **Small and used** beats big and planned.

<br>

### Now · December 2026

**Building** bramble · **Reading** JEPA and latent world models · **Learning** Three.js, GLSL, Blender · **Next** SDE intern at Accenture, summer 2027

Away from the keyboard: Blender and shaders, sim racing, pixel art, small games in Godot, football, and too much Jujutsu Kaisen.

<br>

If any of this sounds like something you're building too, I'd like to hear about it. Open an issue on any repo, or find me at [maxxhaj.github.io](https://maxxhaj.github.io).

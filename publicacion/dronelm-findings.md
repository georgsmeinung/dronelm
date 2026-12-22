# Recognizing Is Not Measuring: What a Small Vision-Language Model Can and Cannot Decide on a Drone

**Jorge Enrique Nicolau**  
Universidad Austral, Argentina

**Ezequiel Nuske**  
Universidad Austral, Argentina

*Condensed version of the master's thesis "Navegación Autónoma de Drones en Entornos Urbanos Simulados con Visión Monocular" (Autonomous Drone Navigation in Simulated Urban Environments with Monocular Vision), supervised by Rodrigo Del Rosso and Ezequiel Nuske. The [full report](https://jorgenicolau.ar/dronelm/informe/00-COVER.html) (in Spanish), the [code](https://github.com/georgsmeinung/dronelm) and the [data](https://bit.ly/dlm-data) are public.*

## Abstract

We evaluate in simulation whether a small vision-language model (VLM) running on board can decide where a single-camera drone should fly, and whether an architecture with a deliberative layer flies better than simpler alternatives. The first question was measured offline against the simulator's exact depth; the second, with 210 flights over six scenarios and comparisons fixed before the data were collected. The 1.6 B-parameter VLM did not separate clear from blocked sectors (AUC 0.53, near chance). A 25 M-parameter monocular depth network did so on the same images (AUC 0.84) in a tenth of the time. The same VLM did carry signal when asked to recognize what appears in patches of an overhead map (AUC 0.81). In flight, the two-loop architecture took 1.4 to 2 times as long as a reactive controller on clear routes, without completing more missions. On obstructed routes, the reactive controller completed none of 20 missions in two of three scenarios, while a state machine with neither depth nor deliberation completed 18 of 20: what separates them is the ability to avoid obstacles and get out of a stall. The advantage of the deliberative layer over the state machine was not established. The hardest failures to diagnose lay in the interfaces between components: none raised a visible error, and while they lasted they hid the fact that the model did not discriminate.

**Keywords:** autonomous drones, monocular vision, vision-language models, monocular depth, optical flow, experimental evaluation, simulation.

## 1. The question

Language models are already used as a reasoning layer for robots, including simulated drones ([Vemprala et al., 2023](#ref-vemprala-2023)). The idea is appealing: a state machine knows only the thresholds it was programmed with, whereas a model that looks at the scene might interpret a situation nobody anticipated. But most of the models that show this ability are large and run on servers. A drone flying between buildings, without a reliable link and on a small budget, needs something that fits in its own computer.

Recent research advances mostly from the other end. There are models that go from image to action ([Sun et al., 2026](#ref-sun-2026)) or follow natural-language instructions ([Saxena et al., 2025](#ref-saxena-2025)), and a survey of the field concludes that deployment depends on verifiable interfaces between what the model says and what the drone does ([Tian et al., 2025](#ref-tian-2025)). We do not propose a new model: we measure what a small one contributes and what breaks when it is integrated.

This work starts from that constrained case, the onboard computer. The drone has a front RGB camera and its telemetry; it has no LiDAR and no depth sensor. All computation fits in an 8 GB consumer GPU, which is also shared with the simulator. Under these conditions we ask two questions:

1. **Can a small VLM, on board and without task-specific training, tell where it is possible to fly?**
2. **Does an architecture with a deliberative layer fly better than a state machine or a purely reactive controller?**

The two are answered separately and with different instruments. This is the methodological decision that weighed most on the outcome: had the model been evaluated only in flight, poor performance would have been confused with control problems, and good performance with help from the rules around it.

There are seven findings (Table 1).

*Table 1. Findings and the section that develops each.*

| # | Finding | Section |
|---|---|---|
| 1 | The VLM does not tell clear from blocked; a depth network 64 times smaller does | [3](#3-the-vlm-does-not-see-distance) |
| 2 | The same VLM carries signal when the question is about recognition, not distance | [4](#4-recognizing-yes-measuring-no) |
| 3 | On clear routes deliberation costs time, and the cost does not come from waiting for the model | [5](#5-on-clear-routes-deliberation-only-costs) |
| 4 | With obstacles, what completes the mission is avoiding them and being able to get out of a stall | [6](#6-with-obstacles-what-matters-is-getting-out) |
| 5 | The advantage of the deliberative layer over a state machine is not established | [7](#7-the-advantage-of-deliberating-is-not-established) |
| 6 | Perception validated at AUC 0.96 in guided scenarios barely beat chance in flight | [8](#8-what-is-validated-on-the-ground-may-not-fly) |
| 7 | The costliest failures were silent and lay in the interfaces | [9](#9-failures-that-give-no-warning) |

## 2. How it was measured

### 2.1 The system

The system places each model where its delay is tolerable (Figure 1).

![System overview: the VLM plans the route on the ground; on board, a fast loop based on optical flow commands velocities and a slow loop based on estimated depth proposes sub-goals](fig/fig1_sistema.en.svg)

*Figure 1. Configuration evaluated in flight. The VLM works only before takeoff. On board, the fast loop is the only one that moves the drone.*

**On the ground**, the operator sets the waypoints and the VLM adjusts the route between them on an overhead map, once per mission.

**On board there are two loops.** The fast one repeats the cycle of looking, deciding and moving roughly every 200 ms. It estimates obstacles from optical flow, that is, the apparent displacement of each image point between two frames. From that flow it subtracts the part produced by the drone's rotation, which carries no information about distance ([Longuet-Higgins and Prazdny, 1980](#ref-longuet-higgins-1980)), and from the remainder it computes the time to collision (TTC): how long until impact if nothing changes ([Lee, 1976](#ref-lee-1976)). It uses no neural networks.

The slow loop runs in its own thread. It takes a frame, divides it into a 3×3 grid of sectors and judges in which of them the drone can advance 15 m. If the direct path is blocked, it proposes a sub-goal: an intermediate point in world coordinates, computed from the drone's position when the image was taken, so that it remains valid even though the drone has moved. This is the classic arrangement of a reactive controller with a deliberative layer on top ([Gat, 1998](#ref-gat-1998)).

The source feeding the slow loop is interchangeable. The original design used the VLM; the configuration that flew uses a depth network, for the reasons shown in Section 3. **In the 210 flights, no language model makes decisions on board.**

### 2.2 The test bench

The bench answers the first question without flying. It takes images from earlier flights, asks each source the same question the slow loop would ask, and compares the answer with a reference label: a sector is clear if the 5th percentile of the simulator's depth is 15 m or more. The system never reads that depth in flight; it is used only for evaluation.

A source passes if its balanced accuracy, the average of the hit rates in each class, is at least 65% and its 95% confidence interval lies above chance. As a complementary measure we report the AUC: the probability that the source scores a randomly chosen clear sector higher than a randomly chosen blocked one ([Fawcett, 2006](#ref-fawcett-2006)). An AUC of 0.5 is a coin toss.

The VLM is LFM2.5-VL-1.6B, quantized to 4 bits and used without fine-tuning (zero-shot). It was chosen because it fits in the memory the simulator leaves free and answers in under a second; the other candidate that fit, Qwen2.5-VL-3B, took 10 to 12 s per image query. The depth network is the small metric variant of Depth Anything V2 ([Yang et al., 2024](#ref-yang-2024)).

### 2.3 The flights

The flights answer the second question. They were run in Cosys-AirSim ([Jansen et al., 2023](#ref-jansen-2023)), a vehicle simulator that runs on Unreal Engine 5.5: the graphics engine renders the front camera image (1080×720 pixels, 90° field of view) and the simulator computes the physics of a multirotor. The three environments are increasingly difficult. **MiniSim** is a flat plane with no objects at all. **TownSim**, built with the Downtown West pack, is a town with streets of varying width, façades and dense groves, whose see-through canopies confuse optical flow. **CitySim**, based on Epic Games' Sample City, is a grid of blocks with buildings 50 to 100 m tall that form urban canyons. Graphics quality was lowered to leave memory for the models, but shadows were kept, because optical flow needs their texture. It is an idealized world: no wind, no sensor noise and no moving obstacles.

There are three control scenarios, with a clear route, and three with obstructions (Table 2).

*Table 2. Scenarios. The first three are the controls.*

| Scenario | Environment | What it tests | Route |
|---|---|---|---:|
| Clear plane | MiniSim | Pure cost of each arm | 181 m |
| Clear city | CitySim | Cost on a medium route | 421 m |
| Clear town | TownSim | Cost on a long route | 598 m |
| Tree-lined corridor | TownSim | Vegetation over the route | 343 m |
| Frontal block | TownSim | A continuous façade straight ahead | 350 m |
| City-block detour | CitySim | Choosing which street to go around by | 391 m |

We compare four ways of deciding, or arms. All share the camera, the optical-flow perception and the translation into velocities:

- **`depth2loop`**: both loops. If the drone stalls, it turns to look in four headings and the depth network picks a way out.
- **`fsm:depth`**: a state machine with fixed thresholds and no deliberative layer, which uses that same sweep when it stalls.
- **`fsm:blind`**: the same state machine with a blind escape: when it stalls it climbs, without looking. It flies only in the obstructed scenarios.
- **`reactive`**: heads for the next waypoint. It neither avoids obstacles nor knows how to get out of a stall. It is the lower bound.

Each combination was repeated 10 times. With five repetitions, the statistical test used cannot yield a p-value below 0.0079, and no comparison would have survived the multiple-comparison correction even if one arm always won.

In the controls we compare the time of completed missions. In the obstructed scenarios we compare SPL, which combines success with path efficiency: it is 0 if the drone does not arrive and approaches 1 the closer its path is to the reference one ([Anderson et al., 2018](#ref-anderson-2018)). The 18 main comparisons, their metrics and the expected results were fixed before the data were collected. They are analyzed with an exact permutation test and Bonferroni correction (α ≈ 0.0028), and we report Cliff's δ ([Cliff, 1993](#ref-cliff-1993)): +1 means that every run of the first arm beat every run of the second; 0, that neither dominates. None of the 210 runs was discarded.

## 3. The VLM does not see distance

We asked the VLM, over 120 frames, which of the nine sectors were clear to 15 m. That makes 1080 judgments. **Balanced accuracy was 53% [50–55%] and AUC was 0.53.** The other formats did no better: of eight questions evaluated, none met the criterion and three always received the same answer. To "can you fly straight for 15 m?", for example, it said yes on all 120 images.

The model does not fail at random but in a recognizable way:

- **It is optimistic.** It declares 82% of the sectors clear, when 56% are. Of the sectors that are actually blocked, it detects 21%.
- **It answers by position.** The top and bottom rows of the grid came out clear in every image. In the middle row, the answer depends more on the column than on the scene.

A system using these answers to choose a detour would be choosing by the place each cell occupies in the grid, not by what lies ahead of the drone.

![AUC of each source: on the distance question, estimated depth reaches 0.84 and the VLM stays between 0.53 and 0.62; on the map-route question, the VLM reaches 0.81](fig/fig2_auc.en.svg)

*Figure 2. The same VLM on two tasks. On the distance task, all four sources judge the same sectors against the same label. The map task uses a different label and a different sample, so its AUC is not directly comparable with those above.*

### 3.1 The answer was in the image

An AUC of 0.53 admits another explanation: that the question cannot be answered from a single image. That is not the case. With the same 1080 sectors and the same label, estimated depth achieved a **balanced accuracy of 76% [73–81%] and an AUC of 0.84**. On the full sample of 625 frames the result holds (75% and 0.83).

The difference in cost points the same way. The depth network has about 25 M parameters, against the VLM's 1600 M, and answered in 82 ms against 880 ms. Its errors are also cautious: of the sectors it marks as clear, only 2% have an obstacle closer than 5 m.

Semantic segmentation, which labels each pixel as building, tree or sky, did not work either (AUC 0.50). This is consistent with the VLM result: knowing *what* is there does not say *how far away* it is. For the same reason, rephrasing the question so that the VLM judged region by region was not enough; it reached 0.62.

There is one caveat in the VLM's favor. The rule applied to the network uses the same statistic from which the label was built, the 5th percentile of depth, so it is tailored to the question. But that is precisely the practical advantage of a specific tool: it produces the quantity the controller needs.

### 3.2 Scope

The result holds for one model, at one quantization, without fine-tuning and on synthetic images of one city. It does not prove that no small VLM can do this. It does show that a model that fits a drone's budget, and answers in flawless format, may not be looking at the scene, and that this goes unnoticed without a label to compare against.

## 4. Recognizing yes, measuring no

In a city, the straight line between two waypoints often crosses a block. From the camera, that is discovered on arrival; on an overhead map, it is visible before takeoff. And seen from above, the question is no longer about distance: one has to recognize whether a line runs along the street or over the buildings.

The first attempt was to show the model the whole route drawn on the map. It did not work: the answer changed with the wording of the question and not with the image. What worked was **breaking the problem into recognition questions**. For each leg, the code generates candidate routes without looking at the map: the straight line, two L-shaped ones, and parallel detours at 25 and 50 m. Every 8 m along each candidate, the map is cropped and the VLM is asked what is in the patch: street, building, trees, parking lot or elevated highway. The route is scored by the mean probability of being passable, and the highest score wins. The model recognizes; the code builds the options and adds up.

With this method, the score separated clear routes from blocked ones with an **AUC of 0.81**, over 59 candidates from 11 legs. It is the only task in the system where the VLM contributed a measurable signal.

### 4.1 Having signal is not the same as improving the plan

The AUC should not be read as a demonstrated benefit, for two reasons.

The first is the sample. Candidates from the same leg share the map and the endpoints, so the effective sample is closer to 11 than to 59, and the value has no reliable interval.

The second matters more. The chosen route turned out clear in 10 of the 11 legs, **the same count as always choosing the straight line**. The plan fixed the only leg whose straight line was blocked, but on another leg it chose a blocked detour when the straight line was clear. On this bench, the net gain is zero. What can be claimed is that the model holds useful information about the map, not that the planner, as it stands, is better than flying straight.

The leg it fixed belongs to the city-block detour. In that scenario, with the plan loaded, even the reactive controller completed all 10 missions, something it did not achieve in either of the other two obstructed scenarios. It hints at how much it can be worth to resolve an obstacle before takeoff. It is not proof, because the scenario was not flown without a plan.

## 5. On clear routes, deliberation only costs

With a clear route there is nothing to decide, and any delay is pure cost. The three controls measure that cost (Table 3).

*Table 3. Mission time on clear routes. Medians over completed missions.*

| Scenario | Route | `reactive` | `depth2loop` | Ratio | Difference |
|---|---:|---:|---:|---:|---:|
| Clear plane | 181 m | 85 s | 165 s | 1.95 | 80 s |
| Clear city | 421 m | 192 s | 286 s | 1.49 | 94 s |
| Clear town | 598 m | 273 s | 380 s | 1.39 | 107 s |

**`depth2loop` took 1.4 to 2 times as long as `reactive`, without completing more missions**: 29 of 30 against 30 of 30. Nor did it fly farther from structures. All three differences are significant and the separation is complete: its fastest run was slower than the slowest `reactive` run.

The prior hypothesis held that this cost would be nearly fixed per mission rather than a percentage. The data are compatible with it: from the shortest to the longest scenario the route grows by a factor of 3.3 and the time difference by only 1.3. If the pattern holds, the cost weighs heavily on short missions and dilutes on long ones. With a single scenario per environment, and environments that differ in more than length, this is a description and not a law.

### 5.1 The prediction was right for the wrong reason

The hypothesis also proposed a cause: the number of queries multiplied by the time each one takes. **That part turned out to be false.** The network answers in 104 to 125 ms from its own thread, and the drone never stops to wait for it.

The time goes to two places. One is the sub-goals the layer proposes even when the route is clear: on the empty plane, where there are no obstacles, it diverted the drone in 27% of the queries and the path was 17% longer. The other is a governor that lowers the speed when visual evidence is missing or after a maneuver, and that was active in 27 to 43% of the cycles. The design does not allow the cost to be split between them.

To make this architecture cheaper, speeding up the model does not help. What is needed is a better decision about when to divert and when to slow down.

## 6. With obstacles, what matters is getting out

Table 4 shows who arrives when the route is obstructed.

*Table 4. Missions completed, out of 10, in the obstructed scenarios.*

| Scenario | `depth2loop` | `fsm:depth` | `fsm:blind` | `reactive` |
|---|---:|---:|---:|---:|
| Tree-lined corridor | 9 | 9 | 9 | **0** |
| Frontal block | 5 | 8 | 9 | **0** |
| City-block detour | 10 | 9 | 5 | 10 |

In the tree-lined corridor and the frontal block, `reactive` got stuck in all 20 runs and exhausted the 20-minute limit. The other three arms completed between 5 and 9 out of 10. This is the firmest result of the work.

It would be easy to credit deliberation or depth, but the `fsm:blind` column rules that out. **That arm has no deliberative layer and uses depth in no decision, and it completed 18 of those 20 missions.** When it gets stuck, it climbs without looking.

The direct comparison points the same way. Between the two state machines, which differ only in how they get out of a stall, the one that looks with depth was no better in these two scenarios: δ on SPL was −0.49 and −0.40, in favor of the blind one, although without statistical significance.

What the three arms that arrive have in common, and the one that does not lacks, is avoidance based on optical flow and **some way of getting out of a stall, however crude**. The experiment does not separate how much each of those two abilities contributes.

The city-block detour qualifies the conclusion. Among buildings 50 to 100 m tall, climbing no longer clears the obstacle, and `fsm:blind` fell to 5 of 10 against 9 of 10 for the version with depth. The difference is not significant, but it goes in the expected direction: a blind escape works as long as the environment forgives.

### 6.1 "Zero collisions" does not mean safe flight

The simulator recorded no collisions in the 210 flights. But its detector sees neither brushing against foliage nor a drone resting on a ledge. Of the 23 missions that failed in the arms with avoidance, **21 ended with the drone resting on or embedded in the geometry**, and in the scenarios with vegetation and façades the minimum distance fell to between 10 and 25 cm.

The safety of this system, then, has not been measured. We report it this way because the indicator, on its own, would lead to the opposite conclusion.

## 7. The advantage of deliberating is not established

The central hypothesis was that, with an obstructed route, `depth2loop` would outperform the state machine. Figure 3 shows the nine planned comparisons.

![Nine SPL comparisons under obstruction: three are significant, all three in favor of depth2loop; in the frontal block the intervals cross zero](fig/fig3_forest.en.svg)

*Figure 3. Cliff's δ on SPL, with 95% bootstrap intervals. Ten runs per arm. Three comparisons are significant: `depth2loop` against `fsm:depth` in the tree-lined corridor and against both state machines in the city-block detour.*

At first sight the hypothesis holds in two of three scenarios: `depth2loop` beats `fsm:depth` in the tree-lined corridor (δ = +0.81) and both state machines in the city-block detour (δ = +1.00). No state machine beats it in any case. Even so, **the advantage cannot be attributed to the deliberative layer**, for four reasons:

1. **The rival was handicapped.** Analysis of the flights revealed two defects in the implementation of the state machine. It counted the initial climb as lack of progress, declared itself stalled right after takeoff and left in another direction. And above 30 m, each attempt to escape upward became a turn that took it off the route. Both make it slower and more prone to failure, and the data do not allow us to estimate by how much. Every comparison against it is biased in favor of `depth2loop`.
2. **Where it should have helped most, it did not.** The frontal block was the clearest case for an intelligent detour. There was no difference in SPL there, and `depth2loop` completed 5 missions of 10, fewer than either state machine.
3. **In the city-block detour, the obstruction was already solved.** The route plan, common to all arms, went around the only blocked leg, to the point that `reactive` completed all 10 missions.
4. **The decisive comparison is missing.** No arm flies `depth2loop` without its deliberative layer. That arm also has other rules the state machine lacks, such as reacting when the accelerometer detects a contact. The contribution of each part cannot be separated.

### 7.1 What the sub-goals did

There is a more direct measurement: how far the drone advances toward its destination in the 20 s following each answer from the layer (Table 5).

*Table 5. Progress toward the destination 20 s after each answer.*

| Scenario | After a sub-goal | After "the direct path is clear" |
|---|---:|---:|
| Tree-lined corridor | 20.3 m | 14.1 m |
| Frontal block | 12.0 m | 15.7 m |
| City-block detour | 18.5 m | 19.0 m |

The layer does not always give the same answer: under obstruction it declared the direct path clear in two thirds to three quarters of the queries, and proposed detours in almost all the rest. But those detours are associated with more progress only in the tree-lined corridor. In the frontal block, with less. The comparison is unfair to the layer, because sub-goals appear precisely where the path is blocked. It does not show that the layer helps.

Nor was the third hypothesis confirmed, that the effect of deliberating relative to the state machine would change sign: harmful on clear routes and favorable with obstacles. `depth2loop` won or tied in all six scenarios, including the clear ones, where it was expected to lose. The most likely reason is, once again, the rival's defects.

The correct conclusion is not that deliberation is useless, but that **this experiment cannot tell**. A less careful analysis would have reported the opposite: two scenarios out of three, large effects, and corrected p-values as low as 0.0002.

## 8. What is validated on the ground may not fly

The time-to-collision estimator was validated before the flights, on three guided runs: an approach to a façade, a stretch between buildings, and turns in place. For detecting a collision within 1, 2 or 3 seconds, AUC was **0.96 to 0.97**, although it fell to between 0.85 and 0.93 in the frontal approach, the most dangerous case.

That validation already held a lesson. The linear correlation between estimated and true time was null (Pearson −0.03), while the rank correlation was moderate (Spearman 0.53). The estimator **ranks risk but does not time it**: it knows that one sector is more dangerous than another, not that 3.2 seconds remain. Ranking is enough to decide when to evade, as long as thresholds are set from data and not read as seconds.

In flight, it was another story. We compared what the system believed it saw with the true distance at 11,642 instants of the `depth2loop` flights. With an obstacle closer than 5 m, the central sector was marked blocked 23% of the time. **Without an obstacle, 17%.** Perception that looked almost perfect on the ground did little better than chance in the air.

The two measurements do not use the same label, and in flight foliage predominates, which is a hard case. Even so, the gap is too large to be put down to that alone. We identified three differences between what was validated and what flew:

- An internal check in the estimator had its sign inverted, which kept TTC confidence low almost all the time.
- The thresholds were calibrated on images 320 pixels wide and used on images 640 pixels wide.
- The estimator is suppressed during turns, and a drone that dodges turns a lot: in the arms that maneuver, perception was fresh in only 37 to 41% of the cycles.

The natural thought is that fixing the sign would be enough. We tried it, offline, on three recorded runs. Obstacle detection rose from 0.20 to 0.37, but false alarms rose with it, from 0.27 to 0.38. **More evasions, with no better judgment.** The error was real, but it was not the explanation.

This finding also changes the reading of Section 6. If perception discriminated so little in flight, then the fact that the arms with avoidance complete their missions is probably due less to seeing well than to being able to get unstuck.

The recommendation is general: an AUC obtained on controlled runs describes those runs. Before trusting it, it must be measured again on the data the complete system produces when it decides for itself, because its own maneuvers change what the camera sees.

## 9. Failures that give no warning

When a system includes a language model, suspicion tends to fall on the model: that it makes things up, reasons badly, or answers in an invalid format. In this project, the hardest failures to find lay **in the interfaces: in what one component delivers and how the next one interprets it**. They occurred during development, in diagnostic runs prior to the 210 flights, and are documented as cases, without measuring their frequency. They fall into six families (Table 6).

*Table 6. Families of interface failures.*

| Failure | What happened | Consequence |
|---|---|---|
| Empty read as clear | Perception without data returned an empty list and control understood "there are no obstacles" | Flying blind |
| Misaligned images | Frames arrived repeated or from another moment | Wrongly inferred motion |
| Wrong scale | A normalization factor of 1/8 was missing | Obstacles everywhere |
| Discarded state | The graph library silently dropped undeclared variables | Accumulated climb of about 356 m |
| Degraded sensors | Swapped color channels; attitude always at zero | Decisions on corrupt data |
| Answer wrongly executed | The VLM's answer was interpreted in another reference frame, or not read | Maneuvers contrary or unrelated to what the model said |

The last family illustrates the problem well. In one case, the model indicated that the heading toward the destination was clear, and the drone turned the other way: the images were labeled with absolute heading and the program read that number as a relative angle. In another, the code looked in the answer for a field that did not exist and, not finding it, used a default value. Every answer ended in the same command, evade right, regardless of what the model had said.

**None of these failures raised an error.** The model returned valid JSON, the program carried on, and the drone flew. Aggregate indicators did not reveal them either; in that period they recorded 75 to 80% of stalls as "resolved", in flights that never reached their destination.

### 9.1 The interface prevented evaluating the model

The most serious consequence was for knowledge, not for flight. While the interface distorted the answers, every bad result had a ready explanation that was not the model. One bug was fixed, a rule was added to compensate for another, and the underlying question, whether the model discriminates at all, remained unanswered. As many as six layers of rules piled up on top of the model's decision. When their effect was measured, none brought the drone closer to its destination.

Only with the interface fixed and a bench with independent labels did the result of Section 3 appear. The ultimate limit was the model's ability; the interface had kept it from being seen.

### 9.2 What did help find them

Four practices worked:

1. **Distinguish "there is none" from "I don't know".** Perception returns an object that states whether it has evidence, and no component may read its absence as free space. It is, in software, the classic warning from statistics: absence of evidence is not evidence of absence ([Altman and Bland, 1995](#ref-altman-1995)).
2. **Store exactly what the model received.** The color swap was discovered by looking at the images sent, not the ones captured.
3. **Reject instead of filling in.** If an answer does not satisfy the schema, it produces no action. A default value turns an error into a command.
4. **Test the assembled system.** The discarded variables disappeared only with the compiled graph; the tests of each part in isolation passed.

## 10. Takeaways for system designers

**Choose the tool by the question.** If the decision depends on a distance, use a model that produces distances. A small VLM can be useful where the decision depends on recognizing something. Being more general did not make it better at the specific task, and it did make it ten times slower.

**Measure the source before letting it decide.** A bench with reference labels costs far less than a flight campaign and answers something flights cannot: whether the component knows how to answer what it is asked. Two checks proved revealing: comparing the answer with the one it would give without looking at the image, and putting the same question to another source to confirm that it has an answer.

**Start with the emergency exit.** Before adding intelligence to choose the best path, make sure the system can get unstuck. In two of three scenarios, simple avoidance with an elementary escape completed 9 missions out of 10 where the controller with neither completed 0.

**Give the rival the same care as your own system.** The main limitation of this work is a baseline with defects, detected once the flights had been made. A weak reference does not invalidate what was measured, but it leaves the most interesting question unanswered.

**Include the missing arm.** To claim that a component contributes, the system must be run without it.

## 11. Limitations

In addition to those already noted, the following should be kept in mind:

- **Everything is simulation.** The simulated dynamics were compared with telemetry from commercial drones and proved more agile and less damped than the real ones; that gap was not corrected. There were no hardware flights.
- **The images are synthetic.** The depth network was evaluated on the same render its labels come from, and may perform worse with a real camera.
- **Repetitions are not independent samples of the world.** The 10 runs of each arm start from the same position, in the same simulator session. The intervals describe the variability of that session, not that of other routes or cities.
- **There is one scenario per type of difficulty.** Until replicated, each effect is a property of that geometry.
- **Power is limited.** With 10 runs, a large effect may fail to reach significance. This happened with `depth2loop` against `fsm:blind` in the tree-lined corridor (δ = +0.73, corrected p = 0.071). "Not significant" reads here as "not detected", not as "nonexistent".
- **Times on clear routes count only completed missions**, so they do not penalize failures.

## 12. What comes next

The immediate step is to close the question left open: fix the state machine, repeat the comparisons and add a `depth2loop` arm without the deliberative layer. Also, fly the obstructed scenarios with and without the route plan, and measure contacts with a detector that sees foliage.

For the VLM there are two paths. One is to repeat the bench with other models, including some that do not fit on board today, to learn whether the limit lies in size, quantization or the task. The other is fine-tuning on the more than 7,500 queries recorded in the obstructed flights, which can be labeled automatically with the simulator's depth. After that comes the transfer to an onboard computer and a real quadrotor.

## 13. Conclusion

A 1.6 B-parameter VLM, on board and without fine-tuning, was of no use for deciding where to fly: it answered in perfect format and with no useful relation to the scene. A depth network 64 times smaller answered the same question from the same images. The VLM showed signal elsewhere, recognizing on a map what lies beneath a route, though still without a demonstrated net improvement.

In flight, deliberation cost time when it was not needed, and it could not be shown to help when it was. What separated completing the mission from getting stuck was more modest: avoiding obstacles and having a way out.

The negative results of this work share an origin. In each case there was an indicator that said otherwise: well-formed answers, "resolved" stalls, zero collisions, an AUC of 0.96, significant differences. What made it possible to read them correctly was having an independent reference to compare them with. **In a system that combines classical control and learned models, auditing what happens between components is a condition for being able to say anything about any one of them.**

## Author contributions

Jorge Enrique Nicolau designed and built the system, ran the experiments and the analysis, and wrote the paper. Ezequiel Nuske supervised the research, reviewed the work and challenged its claims.

## Data and code

- **Data from the 210 flights** (on Google Drive, no DOI yet): [bit.ly/dlm-data](https://bit.ly/dlm-data)
- **Six selected flights** (with DOI): [doi.org/10.57967/hf/12470](https://doi.org/10.57967/hf/12470)
- **Simulation environments**: [bit.ly/dlm-ueenv](https://bit.ly/dlm-ueenv)
- **Code and notebooks**: [github.com/georgsmeinung/dronelm](https://github.com/georgsmeinung/dronelm). NB1 reproduces the flight analysis and NB5 the test-bench analysis.
- **Flights to watch in the browser**: [jorgenicolau.ar/dronelm/vuelos](https://jorgenicolau.ar/dronelm/vuelos/)
- **Details in the full report (in Spanish)**: [methodology](https://jorgenicolau.ar/dronelm/informe/10-METODOLOGIA-EXPERIMENTAL.html), [results](https://jorgenicolau.ar/dronelm/informe/11-RESULTADOS.html), [TTC validation](https://jorgenicolau.ar/dronelm/informe/07-ESTIMACION-TTC.html), [failure modes](https://jorgenicolau.ar/dronelm/informe/09-MODOS-DE-FALLA-LLM.html) and [conclusions](https://jorgenicolau.ar/dronelm/informe/12-CONCLUSIONES.html)

In the code and data, `depth2loop` appears as `slm`, a name inherited from the versions in which the slow loop queried the VLM. The six scenarios of Section 2.3 are, in order, `minisim_clear`, `citysim_clear`, `townsim_clear`, `townsim_ini`, `townsim_calib_cruce_frontal` and `citysim_pilot`.

## References

<a id="ref-altman-1995" class="ref-anchor"></a>Altman, D. G., & Bland, J. M. (1995). Statistics notes: Absence of evidence is not evidence of absence. *BMJ*, *311*(7003), 485. <https://doi.org/10.1136/bmj.311.7003.485>

<a id="ref-anderson-2018" class="ref-anchor"></a>Anderson, P., Chang, A., Chaplot, D. S., Dosovitskiy, A., Gupta, S., Koltun, V., Kosecka, J., Malik, J., Mottaghi, R., Savva, M., & Zamir, A. R. (2018). *On Evaluation of Embodied Navigation Agents*. arXiv:1807.06757. <https://arxiv.org/abs/1807.06757>

<a id="ref-cliff-1993" class="ref-anchor"></a>Cliff, N. (1993). Dominance statistics: Ordinal analyses to answer ordinal questions. *Psychological Bulletin*, *114*(3), 494-509. <https://doi.org/10.1037/0033-2909.114.3.494>

<a id="ref-fawcett-2006" class="ref-anchor"></a>Fawcett, T. (2006). An introduction to ROC analysis. *Pattern Recognition Letters*, *27*(8), 861-874. <https://doi.org/10.1016/j.patrec.2005.10.010>

<a id="ref-gat-1998" class="ref-anchor"></a>Gat, E. (1998). On three-layer architectures. In D. Kortenkamp, R. P. Bonasso, & R. Murphy (Eds.), *Artificial Intelligence and Mobile Robots: Case Studies of Successful Robot Systems* (pp. 195-210). AAAI Press / MIT Press. <https://u.cs.biu.ac.il/~kaminkg/teach/current/intsys/readings/on-three-layer-arch-tla-1998.pdf>

<a id="ref-jansen-2023" class="ref-anchor"></a>Jansen, W., Verreycken, E., Schenck, A., Blanquart, J.-E., Verhulst, C., Huebel, N., & Steckel, J. (2023). *Cosys-AirSim: A Real-Time Simulation Framework Expanded for Complex Industrial Applications*. <https://arxiv.org/abs/2303.13381>

<a id="ref-lee-1976" class="ref-anchor"></a>Lee, D. N. (1976). A theory of visual control of braking based on information about time-to-collision. *Perception*, *5*(4), 437-459. <https://doi.org/10.1068/p050437>

<a id="ref-longuet-higgins-1980" class="ref-anchor"></a>Longuet-Higgins, H. C., & Prazdny, K. (1980). The interpretation of a moving retinal image. *Proceedings of the Royal Society of London. Series B. Biological Sciences*, *208*(1173), 385-397. <https://doi.org/10.1098/rspb.1980.0057>

<a id="ref-saxena-2025" class="ref-anchor"></a>Saxena, P., Raghuvanshi, N., & Goveas, N. (2025). *UAV-VLN: End-to-End Vision Language guided Navigation for UAVs*. <https://arxiv.org/abs/2504.21432>

<a id="ref-sun-2026" class="ref-anchor"></a>Sun, X., Si, W., Ni, W., Li, Y., Wu, D., Xie, F., Guan, R., Xu, H.-Y., Ding, H., & Wu, Y. (2026). *AutoFly: Vision-Language-Action model for UAV autonomous navigation in the wild*. arXiv:2602.09657. <https://arxiv.org/abs/2602.09657>

<a id="ref-tian-2025" class="ref-anchor"></a>Tian, Y., Lin, F., Li, Y., Zhang, T., Zhang, Q., Fu, X., Huang, J., Dai, X., Wang, Y., Tian, C., Li, B., Lv, Y., Kovács, L., & Wang, F.-Y. (2025). UAVs meet LLMs: Overviews and perspectives toward agentic low-altitude mobility. *Information Fusion*. arXiv:2501.02341. <https://arxiv.org/abs/2501.02341>

<a id="ref-vemprala-2023" class="ref-anchor"></a>Vemprala, S., Bonatti, R., Bucker, A., & Kapoor, A. (2023). *ChatGPT for robotics: Design principles and model abilities*. arXiv:2306.17582. <https://arxiv.org/abs/2306.17582>

<a id="ref-yang-2024" class="ref-anchor"></a>Yang, L., Kang, B., Huang, Z., Zhao, Z., Xu, X., Feng, J., & Zhao, H. (2024). Depth Anything V2. *Advances in Neural Information Processing Systems (NeurIPS)*, *37*. arXiv:2406.09414. <https://arxiv.org/abs/2406.09414>. Code and models: <https://github.com/DepthAnything/Depth-Anything-V2>

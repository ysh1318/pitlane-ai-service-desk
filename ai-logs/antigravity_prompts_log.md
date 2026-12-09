# Exported User Prompts & Session Log (Trackaroo Round 2 — PitLane AI)

> **Context Note:** This Antigravity session continued an existing multi-week engineering workspace (used to build the candidate's prior SaaS `JEEMockLab` on React/Tailwind/Cloudflare Workers), so the agent already held the candidate's architectural conventions and deployment workflow in memory—allowing terse steering prompts alongside external Claude Code reviews.

Extracted verbatim from the Antigravity session transcript (`transcript.jsonl`) covering the Trackaroo Round 2 build.

## Prompt #1 (2026-12-08T21:07:39Z)
```text
wait, now tell me how are those evaluated numbers, and also why you didnt used .pages.dev and https://github.com/ysh1318/pitlane-ai-service-desk here you go, and i thought deploying it through git repo was better
```

## Prompt #2 (2026-12-08T21:30:12Z)
```text
done, now i think we should deploy its bakend, should we
```

## Prompt #3 (2026-12-08T21:31:59Z)
```text
i mean we have been working the way that we deploy a worker for it, so i am confused
```

## Prompt #4 (2026-12-08T21:33:05Z)
```text
i mean we have been working the way that we deploy a worker for it, so i am confused
```

## Prompt #5 (2026-12-08T21:38:40Z)
```text
who do you think will be best for creating the UI/UX, cause we need to make that good also, and your credits are running low so
```

## Prompt #6 (2026-12-08T21:54:57Z)
```text
bro the hindi
```

## Prompt #7 (2026-12-08T21:58:26Z)
```text
what is supposed to happen after run live agent clicked
```

## Prompt #8 (2026-12-08T22:17:00Z)
```text
i dont know how many of my peer will create this and at what level
```

## Prompt #9 (2026-12-08T22:25:28Z)
```text
C:\Users\YASH\Pictures\download\temp\pitlane-ai-service-desk see this, take the things from UI that you think are good and push it
```

## Prompt #10 (2026-12-08T22:29:16Z)
```text
i want you to copy this conversation file into C:\Users\YASH\Pictures\download\chat so that when i will place them in new antigravity session, i will be able to start right were i left
```

## Prompt #11 (2026-12-08T22:29:47Z)
```text
i want you to copy this conversation file the real one which stays in antigravity brain... into C:\Users\YASH\Pictures\download\chat so that when i will place them in new antigravity session, i will be able to start right were i left
```

## Prompt #12 (2026-12-08T22:33:54Z)
```text
and we are definatly into impressing another AI agent actually, like ofc no one is gonna go through the codebase\
```

## Prompt #13 (2026-12-09T06:23:40Z)
```text
we created a simulation a kind of shower or explainner, i wonder if they want working startup like platform, just asking so dont rush running
```

## Prompt #14 (2026-12-09T07:15:04Z)
```text
Quick status: the rule-based safety net has 0 wrong escalations on the dev set and misses 2 safety threads, so I'm adding a few general safety phrases and re-checking, then packaging the patch.

I've read the whole repo and made one patch. I couldn't run it end to end, because this sandbox has no network and no FastAPI. It compiles, and I checked the new rules against your dev labels.

**What the patch does** (`safety_net.py` is new, and `main.py` changes are in `main.py.diff`):
1. **`/process` no longer returns a 500 when something fails.** If the LLM, schema validation or the tools fail, it now creates one idempotent ticket and returns a valid ticket with `needs_human: true`. Before this, a failed thread got no ticket at all, and the brief says abstaining costs less than being wrong.
2. **CRM lookup failures no longer kill the thread.** If the customer lookup fails after its retries, the pipeline continues without customer data.
3. **Escalation no longer depends on one LLM call.** A small set of high-precision rules, run only on customer messages, adds `legal_threat` and `safety_risk` (consumer court, lawyer, FIR, brakes failing, smoke, "don't feel safe", steering going heavy). The rules overrule an LLM `angry` verdict, since legal outranks safety outranks angry. On your 60 labelled threads they give 5 correct and 0 wrong, with no misses on legal or safety escalations. A caveat: I added the last few safety phrases after seeing D029 and D035, so that 5/5 is partly tuned to t
```

## Prompt #15 (2026-12-09T07:16:58Z)
```text
apply it
```

## Prompt #16 (2026-12-09T11:18:00Z)
```text
the prompts logs are not reliable for my case, as you(my agent) is running with a context of whole JEEMockLab development and flow. so i didnt had to tell you any much about what to do
```

## Prompt #17 (2026-12-09T12:14:00Z)
```text
C:\Users\YASH\Desktop\temp down\pitlane-ai-service-deskv02\pitlane-ai-service-desk, claude made some changes, adapt it
```

## Prompt #18 (2026-12-09T12:48:42Z)
```text
Most of what's left depends on running the real model.
- Run eval/run_dev.py and eval/score.py, then upload the eval/outputs/ folder and the score output.
- Don't change prompts blind, see which threads fail, where and why.
- Fix the real misses, checked on threads the prompt never saw.
- Decide on abstaining, using real numbers.
thats form my side, what is your say on this
```

## Prompt #19 (2026-12-09T13:36:43Z)
```text
ya we ran this to catch the failing points and to improve it so thats what we will do. also why status query and complaint fall down, also improving doesnt mean that we will just ensure that we get those threads correct, we need to improve model not score, better model automatically byproducts better score and output
```

## Prompt #20 (2026-12-09T14:21:49Z)
```text
yes, and to improve further, do research on how this type of systems are tested, and most probably there would be some systems out there form which we can learn, then we can improve it further
```

## Prompt #21 (2026-12-09T14:26:38Z)
```text
yes go on, then we will summon groq to check it relentlessly further
```

## Prompt #22 (2026-12-09T14:42:27Z)
```text
check it [uploaded live Cockpit screenshots verifying Devanagari UTF-8 & plain-language advisor UX]
```

## Prompt #23 (2026-12-09T14:46:42Z)
```text
get the full sized screenshot of landing page and apply the idustry standard, also we have no uploaded the images for landing page yet ( dont generate yourself)
```

## Prompt #24 (2026-12-09T14:56:22Z)
```text
is this how it is supposed to look, i mean werent there it was supposed already ran and should be showing the hilighted text and side panel information and all that
```

## Prompt #25 (2026-12-09T19:57:57Z)
```text
the readme on repo, for whom it is, it diesnt make sense
```

## Prompt #26 (2026-12-10T01:40:17+05:30)
```text
now the AI logs, well this chat context is litrally enough to make agents like those with 2,3 words given that idea and data is given
```

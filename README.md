# 💬 Gossip

**Universal AI System Integration Layer**

*Let your AIs talk about what they discussed with you*

---

## 🎯 The Integration Problem

AI conversations are trapped in silos. When you:
- Hit Claude's usage limit
- Want ChatGPT's perspective on a Claude discussion
- Experience a system failure
- Need to share context with a colleague using Gemini
- Watch long conversations slow to a crawl

**You lose context. You start over. The hot iron cools.**

Current AI systems don't interoperate. There's no standard way to transfer conversation context between platforms. Until now.

---

## 💡 What is Gossip?

Gossip is a **universal integration layer** for AI conversations. It creates portable context files that work with any AI system, solving the fundamental interoperability problem.

```
┌─────────────┐
│   Claude    │ ─┐
└─────────────┘  │
                 │    ┌──────────────┐
┌─────────────┐  ├───▶│    Gossip    │◀──┐
│  ChatGPT    │ ─┘    │  Integration │   │
└─────────────┘       │    Layer     │   │
                      └──────────────┘   │
┌─────────────┐                          │
│   Gemini    │ ─────────────────────────┤
└─────────────┘                          │
                                         │
┌─────────────┐                          │
│    Grok     │ ─────────────────────────┘
└─────────────┘

        Universal Format = Universal Compatibility
```

### System Integration Features

✅ **Cross-Platform Transfer**: Move conversations between any AI systems  
✅ **Context Preservation**: Full reasoning chains, not just text logs  
✅ **Zero Lock-In**: Your data, portable everywhere  
✅ **File Support**: Attachments travel with context  
✅ **API-Ready**: JSON format for programmatic integration  
✅ **Privacy-First**: Everything runs locally, no servers

---

## 🚀 Quick Start

### Browser Tool (No Installation)

1. **Download and open `Gossip.html`**
2. **Fill in your conversation details**
3. **Click "Generate Gossip"**
4. **Copy and paste into any AI**

**Done.** The new AI picks up exactly where you left off.

### Python Integration

```bash
pip install -e ".[dev]"   # or: pip install pytest && PYTHONPATH=. python -m pytest -q
python -m pytest -q
python gossip.py info DEMO_this_conversation.gossip.txt
```

```python
from gossip import Gossip

# Create portable context
g = Gossip(
    topic="Space-based Solar Power",
    summary="Discussed exawatt-scale orbital systems...",
    source_ai="claude",
    key_points=["2050 timeline", "SpaceX partnership"],
    open_questions=["Cost sensitivity?", "Radiation shielding?"]
)

g.add_file("proposal.pdf")
g.save("conversation.gossip")

# Resume anywhere
loaded = Gossip.load("conversation.gossip")
prompt = loaded.generate_resume_prompt(target_ai="chatgpt")
# Paste prompt into ChatGPT → Seamless continuation
```

---

## 🔗 System Integration Architecture

### How Gossip Enables AI Interoperability

**Traditional Approach** (Broken):
```
Claude conversation → Hit limit → Start over with ChatGPT
Lost: All context, reasoning, decisions, momentum
```

**Gossip Integration** (Works):
```
Claude conversation → Create Gossip → Load in ChatGPT
Preserved: Complete context, reasoning chains, continuity
```

### Integration Capabilities

- **Cross-Platform Transfer**: Seamless AI-to-AI context migration
- **Format Layer**: Universal .gossip files (JSON-based, 5-20 KB)
- **Transport Layer**: File system, cloud storage, Git-compatible
- **AI Layer**: System-agnostic with platform-specific optimizations

---

## 💎 Real-World Integration Scenarios

### Multi-AI Workflow
```
Research:        Claude (analytical depth)
   ↓ Gossip
Implementation:  ChatGPT (code generation)
   ↓ Gossip
Testing:         Gemini (alternative perspective)
   ↓ Gossip
Review:          Grok (fresh evaluation)
```

### Usage Limit Management
```
9:00 AM  - Start with Claude
11:00 AM - Create Gossip (hit limit) → Load in ChatGPT
2:00 PM  - Create Gossip → Load back in Claude
```

### Team Collaboration
```
Dev A: Requirements analysis with Claude → Create Gossip
Dev B: Load Gossip in ChatGPT → Implementation
Dev C: Load updated Gossip in Gemini → Testing
```

---

## 📦 What's Included

1. **Gossip.html** - Complete browser tool (no installation)
2. **gossip.py** - Python library & CLI for automation
3. **README.md** - This file
4. **SPECIFICATION.md** - Format documentation

---

## 🛠️ Technical Details

### File Format (.gossip)

```json
{
  "version": "1.0",
  "gossip_id": "gossip_abc123",
  "created": "2025-12-17T00:00:00Z",
  "metadata": {
    "topic": "Project discussion",
    "source_ai": "claude"
  },
  "context": {
    "summary": "Full context...",
    "key_points": ["Decision 1", "Decision 2"],
    "open_questions": ["Question 1"]
  },
  "files": [{
    "name": "doc.pdf",
    "encoding": "base64",
    "data": "..."
  }],
  "continuation": "Next step..."
}
```

### What is actually measured

The 93–98% “context accuracy / success rate” table that previously appeared
here was **not accompanied by a test harness or recorded protocol**, and it
was **not reproduced** in the 2026-11 audit. Those figures are withdrawn.

What this repository does measure:

- `Gossip.save` / `Gossip.load` round-trip for JSON and for the
  human-readable text format (see `tests/test_gossip.py`).
- The included demo, `DEMO_this_conversation.gossip.txt`, now loads.
  A JSON copy is `DEMO_this_conversation.gossip`.
- Size comparison of the two encodings of the *same* summary (not
  compression of an original transcript). On the demo, compact JSON is
  **76.7%** the size of the text form (3729 vs 4861 bytes). The old CLI
  “Compression Ratio” printed `human/json`, so a *larger* text file was
  reported as 478.6% “compression.” That formula is gone.

---

## 🌟 Why Gossip Matters

**Before Gossip**:
- Conversations trapped per AI
- Context lost at system boundaries
- No way to chain AI strengths
- Usage limits = start over

**After Gossip**:
- Move conversations freely
- Perfect context transfer
- Multi-AI workflows
- Seamless continuity

---

## 🚧 Roadmap

**v1.0** (Current): Core format, browser tool, Python library  
**v1.1** (Next): Browser extension, real-time capture, diffs  
**v2.0** (Future): Native integrations, streaming, encryption

---

## 🤝 Contributing

Gossip is an **open standard**. Build:
- Browser extensions for one-click capture
- Native AI platform integrations
- Language libraries (JavaScript, Rust, Go)
- Analysis and search tools

**No restrictions. Build freely.**

---

## ❓ FAQ

**Q: Different from chat exports?**  
A: Gossip stores a structured summary, key points, open questions, and a continuation prompt, not a full chat export. It does not compress an original transcript.

**Q: Will all AIs understand it?**  
A: The file is plain text or JSON plus instructions for the receiving model. Transfer quality depends on how complete the summary is; no 93–98% success rate was measured in the 2026-11 audit.

**Q: Can I automate it?**  
A: Absolutely. Use Python library or build custom integrations.

**Q: File size limits?**  
A: No hard limits. Keep under 1 MB for best compatibility. Typical: 5-20 KB.

**Q: Is it secure?**  
A: Runs locally, you control the files. Add encryption if needed.

---

## 🎉 Get Started Now

1. Open **Gossip.html** in your browser
2. Create your first Gossip from any AI conversation
3. Test it by resuming in a different AI
4. Experience seamless AI interoperability

---

**💬 Gossip: Because AI conversations should be as portable as your documents.**

*Universal Integration Layer for AI Conversations*


Repository: https://github.com/ZodiacDog/GOSSIP

Contact: ML Innovations Research Lab (Michael L. McKnight), Pheba, Mississippi — ml.innovation.research.lab@gmail.com

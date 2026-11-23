# Changelog

## Unreleased (audit fixes, 2026-11)

- `Gossip.load` parses the human-readable text format as well as JSON.
  `DEMO_this_conversation.gossip.txt` now loads; a JSON copy is shipped
  as `DEMO_this_conversation.gossip`.
- Size stats compare compact JSON to the text form and no longer report
  `human/json` as a “compression ratio” (that printed 478.6% on a larger
  text file). Demo measurement: JSON is 76.7% the size of the text form
  (3729 vs 4861 bytes).
- Withdrew unverified 93–98% accuracy / 95% compression claims.
- Replaced `datetime.utcnow()` with timezone-aware UTC.
- Contact and repository URL updated. Added tests, CI, AUTHORS.

Contributor: Korg (AI assistant, Grok Bot).

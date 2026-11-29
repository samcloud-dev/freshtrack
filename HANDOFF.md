# HANDOFF — FreshTrack

Last updated: 2026-11-29 by Claude (claude.ai chat)

## Where we are
- main is at c562ae0: landing page at /, household app at /app (PR #32).
- api + PostgreSQL run on Minikube. web image is on Docker Hub but NOT deployed.
- Email reminders (expiry-checker CronJob): planned.

## Next step (one small step)
- Write the web Deployment, Service and Secret manifests in deploy/k8s/
  and deploy web to Minikube. Samson writes them; the agent guides and reviews.

## Open questions
- (none yet)

## Session log (newest first)
- 2026-11-29 · Claude (chat): read the repo, proposed AGENTS.md + HANDOFF.md.

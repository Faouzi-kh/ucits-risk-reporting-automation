# n8n — phase orchestration (pas Phase 1)

Décision : n8n **auto-hébergé Community**, jamais n8n Cloud dans le chemin critique.
Workflow cible exporté en JSON dans ce dossier : planification → vérification fichiers/manifeste → lancement scripts locaux → attente validation humaine (Wait/Form) → journal → notification locale.

Limites Community à assumer : pas de partage workflows/credentials, pas de SSO, pas de secrets externes, pas de Git natif. Sauvegarde = export JSON versionné ici + sauvegarde du dossier n8n local.

Installation différée : Docker seulement si déjà présent et éligible, sinon Node.js/npm local. Ne rien installer avant la phase orchestration.

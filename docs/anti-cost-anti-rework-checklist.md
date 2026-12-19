# Checklist anti-coût / anti-rework — décisions verrouillées

Vérifié le 18 décembre 2026 sur sources officielles. Revérifier avant publication ou usage client : les offres gratuites changent.

## Règle d'or

Un outil n'entre dans le chemin critique que si les quatre réponses sont oui :
1. gratuit sans carte ni essai qui expire ?
2. données exportables en format ouvert ?
3. remplaçable sans réécrire le métier ?
4. licence compatible avec démonstration publique puis usage chez un client ?

Sinon : optionnel, documenté, jamais bloquant.

## Décisions verrouillées

| Sujet | Décision | Pourquoi / piège évité |
|---|---|---|
| Format canonique | CSV UTF-8, virgule, dates ISO, décimale point ; JSON pour manifestes | Lisible par Databricks, Power BI, Python, Excel, SQL Server ; aucune migration |
| Python | Bibliothèque standard uniquement en Phase 1 | Aucun `pip install`, aucun conflit de versions |
| Databricks | **Free Edition**, jamais Free Trial | Trial = crédits 28 jours puis suppression/migration ; Free Edition = gratuit durable mais non commercial, quotas, Internet sortant restreint |
| Collecte API | En local, dépôt de fichiers ensuite | Évite de dépendre de l'Internet sortant restreint de Free Edition |
| Git/GitHub | Git local d'abord ; GitHub Free public plus tard | Dépôts publics illimités ; aucun Git LFS, aucune donnée brute lourde |
| Power BI | Desktop local, fichier PBIX, captures/vidéo/PDF | Desktop gratuit ; publier/partager dans le Service exige Pro/PPU ou capacité payante |
| Power BI Publish to web | **Interdit dans ce projet** | Exposition publique et gouvernance inadaptées au discours finance |
| Power Automate | Optionnel, connecteurs standard seulement si déjà licencié | Premium, gateway, Dataverse, RPA non assisté = licences payantes ; essai 90 jours = impasse |
| Validation humaine | Référence : n8n Wait/Form + journal CSV/JSON | Fonctionne sans Microsoft 365 ni licence |
| n8n | Auto-hébergé Community, workflows exportés JSON | Cloud payant évité ; limites : partage, SSO, secrets externes, Git natif |
| n8n installation | Différer ; Docker seulement si déjà présent et éligible, sinon Node/npm local | Évite d'installer Docker Desktop juste pour Phase 1 et ses conditions d'éligibilité |
| Kaggle | Optionnel, local uniquement, jamais redistribué | Compte requis pour télécharger ; licence du dataset ≠ droits sur la source amont |
| Prix | Simulés par défaut ; Kaggle seulement en enrichissement local | Le projet ne dépend d'aucune licence de marché |
| Secrets | Aucun secret dans Git, notebooks ou captures | Évite rotation et fuite |
| Nommage | `bronze_`, `silver_`, `gold_`, `dim_`, `fact_`, `audit_` | Portable Databricks/SQL Server |
| Règles métier | SQL/Python versionnés, paramètres explicites | Pas de logique cachée dans un outil propriétaire |

## Vérifications officielles

### Databricks Free Edition
Gratuit, non commercial, serverless uniquement, 1 SQL Warehouse 2X-Small, 5 tâches de job concurrentes max, 1 pipeline actif par type, Internet sortant restreint, quota pouvant arrêter le compute, 1 workspace/metastore, pas de SLA. Ne pas choisir le Free Trial commercial à crédits.
Source : https://docs.databricks.com/aws/en/getting-started/free-edition-limitations
Comparaison : https://docs.databricks.com/gcp/en/getting-started/free-trial-vs-free-edition

### GitHub Free
Dépôts publics et privés illimités pour compte personnel, fonctionnalités limitées en privé. Le projet public n'a besoin ni Pro ni LFS si les données lourdes restent hors Git.
Source : https://docs.github.com/en/get-started/learning-about-github/githubs-plans

### Power BI
Desktop gratuit pour créer localement. Licence gratuite du Service : contenu personnel seulement ; publier dans un workspace applicatif et partager exigent Pro ou PPU, sauf capacité Premium/F64+ payante pour les lecteurs.
Sources : https://learn.microsoft.com/lb-lu/power-bi/personas/business-user/end-user-faq
https://learn.microsoft.com/en-us/power-bi/create-reports/tutorial-end-to-end-power-bi

### n8n Community auto-hébergé
Gratuit sous Sustainable Use License si seuls l'utilisateur/son organisation créent ou modifient les workflows ; clients recevant les résultats sans accès éditeur : permis selon FAQ officielle. Héberger n8n comme service où des clients construisent leurs workflows, white-label ou fonctions à clé : licence commerciale. Cloud = abonnement.
Source : https://support.n8n.io/article/can-i-use-your-license-for-my-use-case

### Power Automate
Licence Free/seeded Microsoft 365 : connecteurs standard seulement. Premium/connecteurs premium/custom, RPA : licence payante ou essai. Donc hors chemin critique.
Sources : https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/types
https://learn.microsoft.com/en-us/power-platform/admin/power-automate-licensing/faqs

### BCE
API SDMX sans clé. Réutilisation libre avec citation BCE, reproduction exacte, mention des transformations ; taux de référence informatifs, pas transactionnels.
Source API : https://data.ecb.europa.eu/help/api/data

### Python / PowerShell
Python gratuit depuis python.org/Microsoft Store. Windows PowerShell 5.1 est intégré à Windows ; PowerShell 7 est open source et gratuit. Les scripts du projet restent compatibles 5.1 quand possible.
Sources : https://docs.python.org/3/using/windows.html
https://learn.microsoft.com/en-us/previous-versions/powershell/scripting/install/installing-windows-powershell?view=powershell-7.3

### Kaggle
Compte gratuit, mais téléchargement et licence propres à chaque dataset. Une licence affichée ne purge pas les droits de la source amont (ex. Yahoo Finance). Décision : optionnel, local, non redistribué, jamais bloquant.

## Avant d'ajouter quoi que ce soit

- [ ] Prix après essai vérifié sur page officielle
- [ ] Carte bancaire non requise
- [ ] Export complet testé
- [ ] Alternative gratuite nommée
- [ ] Licence démonstration + client relue
- [ ] Données personnelles/client absentes
- [ ] Décision ajoutée à ce fichier avec date et source

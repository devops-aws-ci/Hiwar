# Hiwar — backlog produit & technique

> Hiwar (« dialogue » en arabe) est un outil de messagerie d'équipe équivalent
> à Slack : espaces de travail, canaux, messages directs, fils de discussion,
> réactions, temps réel, recherche — et **import d'historique** (anciens
> messages avec leurs dates de création/modification d'origine).
>
> Stack et conventions reprises du projet modèle **tikka.io** :
> FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 + SQLite (backend),
> React 18 + Vite 5 + TypeScript strict + Tailwind + shadcn/ui maison
> (frontend), pytest, nginx + systemd (ops), CI GitHub Actions.

Légende statut : ⬜ à faire · 🟡 en cours · ✅ terminé · ⏸️ reporté

Ce fichier est mis à jour à chaque étape de développement (colonne
« Statut » + journal d'avancement en bas de page).

---

## Règle de base transverse — import d'historique

Toute la conception du modèle de messages part de cette exigence :

- `messages.created_at` **n'est pas forcé par le serveur** lors d'un import :
  il reprend la date d'origine. `updated_at` / `edited_at` aussi.
- L'ordre d'affichage est **chronologique sur `(created_at, id)`**, jamais
  sur `id` seul (un message importé aujourd'hui peut dater de 2019).
- Les marqueurs de lecture (non-lus) reposent sur un **horodatage**
  (`last_read_at`), pas sur un id de message.
- Chaque message importé porte `source = imported`, un `external_id`
  (identifiant d'origine) et le lot d'import (`import_batch_id`) :
  l'import est **idempotent** (réimporter le même fichier ne duplique rien,
  contrainte unique `(channel_id, external_id)`).
- Les auteurs inconnus sont créés comme **utilisateurs importés**
  (sans mot de passe, non connectables) et rattachés à l'espace de travail ;
  ils pourront être « réclamés » plus tard par un vrai compte.

---

## Epics & items

### E0 — Socle technique
| ID | Item | Statut |
|---|---|---|
| E0-1 | Arborescence monorepo `backend/` `frontend/` `ops/` `docs/` | ✅ |
| E0-2 | Backend FastAPI : config pydantic-settings, session SQLAlchemy, Base avec naming convention, logging, `/api/health` | ✅ |
| E0-3 | Alembic (`render_as_batch=True`), première migration | ✅ |
| E0-4 | Tests pytest : base SQLite en mémoire, fixtures client/auth | ✅ |
| E0-5 | Frontend Vite + React + TS strict + Tailwind + composants shadcn maison | ✅ |
| E0-6 | `CLAUDE.md`, `README.md`, `backend/MODELE_DONNEES.md` | ✅ |
| E0-7 | CI GitHub Actions (pytest + build front) | ✅ |
| E0-8 | Ops : nginx (proxy `/api` + WebSocket `/api/ws`), systemd, script de redéploiement | ✅ |

### E1 — Authentification & profils
| ID | Item | Statut |
|---|---|---|
| E1-1 | Inscription (`POST /api/auth/register`) email + mot de passe + nom affiché | ✅ |
| E1-2 | Connexion JWT (OAuth2 password flow), `GET /api/auth/me` | ✅ |
| E1-3 | Mise à jour du profil (nom, titre, statut texte, couleur d'avatar) | ✅ |
| E1-4 | Utilisateurs importés non connectables (mot de passe NULL) | ✅ |
| E1-5 | Changement de mot de passe | ✅ |
| E1-6 | Réclamation d'un compte importé (invitation par email) | ✅ |

### E2 — Espaces de travail (workspaces) & membres
| ID | Item | Statut |
|---|---|---|
| E2-1 | Créer / lister / consulter un espace de travail (slug unique) | ✅ |
| E2-2 | Rôles `owner` / `admin` / `member` ; contrôle d'accès par rôle | ✅ |
| E2-3 | Code d'invitation (rejoindre un espace via un code) | ✅ |
| E2-4 | Ajouter un membre par email (admin), liste des membres | ✅ |
| E2-5 | Canal `#general` créé automatiquement, tout nouveau membre y est ajouté | ✅ |
| E2-6 | Retirer un membre / changer son rôle | ✅ |

### E3 — Canaux
| ID | Item | Statut |
|---|---|---|
| E3-1 | Créer un canal public ou privé (nom normalisé `a-z0-9-_`) | ✅ |
| E3-2 | Parcourir les canaux publics, rejoindre / quitter | ✅ |
| E3-3 | Membres d'un canal privé : ajout par un membre du canal | ✅ |
| E3-4 | Sujet / description modifiables, archivage | ✅ |
| E3-5 | Liste « mes canaux » avec compteur de non-lus | ✅ |

### E4 — Messages
| ID | Item | Statut |
|---|---|---|
| E4-1 | Poster un message (texte, markdown léger) | ✅ |
| E4-2 | Historique paginé par curseur chronologique `(created_at, id)` | ✅ |
| E4-3 | Modifier son message (`edited_at`), supprimer (soft delete) | ✅ |
| E4-4 | Fils de discussion (threads) : réponses, `reply_count`, `last_reply_at` | ✅ |
| E4-5 | Rendu : regroupement par auteur, séparateurs de jours JJ/MM/AAAA | ✅ |
| E4-6 | Badge « importé » + date d'origine sur les messages importés | ✅ |

### E5 — Messages directs
| ID | Item | Statut |
|---|---|---|
| E5-1 | Ouvrir (ou retrouver) une conversation 1-1 | ✅ |
| E5-2 | Conversation de groupe (2 à 8 personnes) | ✅ |
| E5-3 | Section « Messages directs » dans la barre latérale | ✅ |

### E6 — Réactions & mentions
| ID | Item | Statut |
|---|---|---|
| E6-1 | Ajouter / retirer une réaction emoji (toggle) | ✅ |
| E6-2 | Mentions `@nom` mises en évidence | ✅ |
| E6-3 | Compteur de mentions non lues | ✅ |

### E7 — Non-lus & état de lecture
| ID | Item | Statut |
|---|---|---|
| E7-1 | `last_read_at` par (canal, membre), marquer comme lu | ✅ |
| E7-2 | Compteur de non-lus par canal (basé sur l'horodatage) | ✅ |

### E8 — Temps réel
| ID | Item | Statut |
|---|---|---|
| E8-1 | WebSocket authentifié `/api/ws?token=…` | ✅ |
| E8-2 | Diffusion des événements `message.created/updated/deleted`, `reaction.updated`, `channel.updated` aux membres | ✅ |
| E8-3 | Reconnexion automatique côté client | ✅ |
| E8-4 | Indicateur « est en train d'écrire… » | ✅ |
| E8-5 | Présence (en ligne / absent) | ✅ |
| E8-6 | Bus inter-workers (Redis pub/sub) pour plusieurs workers uvicorn | ⏸️ |

### E9 — Import d'historique (exigence utilisateur)
| ID | Item | Statut |
|---|---|---|
| E9-1 | Modèle : `source`, `external_id`, `import_batch_id` sur les messages ; table `import_batches` | ✅ |
| E9-2 | Format JSON natif Hiwar (canaux → messages, threads, réactions, dates d'origine) | ✅ |
| E9-3 | Format CSV (une ligne = un message) | ✅ |
| E9-4 | Export Slack (.zip : `users.json`, `channels.json`, `<canal>/<jour>.json`) | ✅ |
| E9-5 | Idempotence (réimport sans doublon), mode simulation (`dry_run`) | ✅ |
| E9-6 | Création des auteurs inconnus (utilisateurs importés) et des canaux manquants | ✅ |
| E9-7 | Journal des imports (compteurs, erreurs par ligne) — `GET /api/workspaces/{id}/imports` | ✅ |
| E9-8 | Écran d'import (admin) : upload, simulation, résultat | ✅ |
| E9-9 | Script CLI `scripts/import_messages.py` pour les gros volumes | ✅ |
| E9-10 | Import des pièces jointes d'un export Slack | ✅ |

### E10 — Recherche
| ID | Item | Statut |
|---|---|---|
| E10-1 | Recherche plein texte dans les canaux accessibles (filtres canal, auteur, dates) | ✅ |
| E10-2 | Index FTS5 SQLite | ✅ |

### E11 — Fichiers
| ID | Item | Statut |
|---|---|---|
| E11-1 | Joindre des fichiers à un message (dossier `uploads/`, 10 Mo max) | ✅ |
| E11-2 | Aperçu des images dans le fil | ✅ |

### E12 — Confort & administration (après MVP)
| ID | Item | Statut |
|---|---|---|
| E12-1 | Messages épinglés par canal | ✅ |
| E12-2 | Éléments enregistrés (favoris personnels) | ✅ |
| E12-3 | Notifications navigateur | ✅ |
| E12-4 | Export d'un canal (JSON natif — symétrique de l'import) | ✅ |
| E12-5 | Mode sombre | ✅ |
| E12-6 | PWA installable | ✅ |

---

## Journal d'avancement

| Date | Étape | Détail |
|---|---|---|
| 2026-12-14 | Backlog | Rédaction du backlog et de la règle d'import. |
| 2026-12-14 | E0 + E1 | Socle backend/frontend/ops/CI repris de tikka ; auth JWT, inscription (réclame un utilisateur importé), profil, mot de passe. |
| 2026-12-14 | E2 + E3 | Workspaces (rôles, code d'invitation, #general auto), canaux publics/privés, archivage, DM côté API. Non-lus et UI à suivre. |
| 2026-12-14 | E4/E6/E7/E11 | Messages (curseur chronologique created_at+id), fils, édition/suppression logique, réactions, mentions <@id>, non-lus horodatés (historique importé jamais non lu), pièces jointes. Modèle prêt pour l'import (source, external_id unique, import_batches). |
| 2026-12-14 | E9 | Import d'historique : JSON natif, CSV, export Slack ; dates d'origine conservées, idempotent (external_id / empreinte), simulation, auteurs importés réclamables, journal, CLI, docs/IMPORT.md. Écran à suivre (E9-8). |
| 2026-12-14 | E8 + E10 | WebSocket authentifié, diffusion des événements (isolation des canaux privés), routes d'upload/import synchrones pour ne pas bloquer la boucle ; recherche multi-termes avec filtres. |
| 2026-12-14 | UI | Interface complète : rail des espaces, barre latérale avec non-lus temps réel, fil de messages (jours JJ/MM/AAAA, regroupement, badge importé + date d'origine), fils, réactions, mentions avec autocomplétion, pièces jointes, recherche, administration (membres, invitation, import avec simulation + journal). Parcours vérifié dans le navigateur (2 utilisateurs). |
| 2026-12-14 | E12-4 | Export d'un canal au format JSON natif (GET /channels/{id}/export + bouton UI) ; aller-retour export → import vérifié par test (dates, fils, réactions, mentions). |
| 2026-12-14 | E6-3 | Compteur de mentions non lues par canal (`mention_count`, fils inclus, même référence horodatée que les non-lus) ; badge @N dans la barre latérale, mis à jour en temps réel. |
| 2026-12-14 | E8-4 + E8-5 | Indicateur de saisie (trame WS `typing`, droits d'écriture vérifiés, limité à 1 envoi / 3 s, affiché 6 s, canal ou fil) et présence (premier/dernier socket → `presence.updated` aux co-membres, GET /workspaces/{id}/presence, pastille dans les MP). Vérifié à 2 navigateurs. |
| 2026-12-14 | E12-1 + E12-2 | Épingles partagées (`messages.pinned_at/pinned_by_id`, import `pinned` / Slack `pinned_to` avec date d'origine, export) et éléments enregistrés personnels (table `saved_messages`) ; migration 0004 ; fenêtre « Messages épinglés » et page « Éléments enregistrés ». Vérifié dans le navigateur. |
| 2026-12-14 | E0-CI | CI/CD alignée sur tikka.io : tests + build artefact + déploiement EC2 via S3/SSM (ignoré tant que les secrets AWS sont absents) ; script de déploiement accepte le dist/ de la CI. |
| 2026-12-14 | E12-5 | Mode sombre : jetons `.dark`, variantes des couleurs codées en dur, choix Clair / Sombre / Système dans le menu du compte (localStorage, suit l'OS par défaut). |
| 2026-12-14 | E12-3 | Notifications navigateur (opt-in dans le menu du compte) pour les messages directs et mentions, sauf si l'onglet est visible sur ce canal ; clic → ouvre le canal / fil. Vérifié (mention + nouveau MP notifiés, message ordinaire ignoré). |
| 2026-12-14 | E10-2 | Index FTS5 (`messages_fts`, migration 0005, triggers → messages natifs ET importés indexés, historique existant réindexé) : recherche par préfixe insensible casse/accents, saisie protégée contre la syntaxe FTS, repli LIKE hors SQLite. |
| 2026-12-14 | E9-10 | Pièces jointes de l'export Slack (`__uploads/<id>/<nom>`) importées comme vraies pièces jointes à la date d'origine ; refusées/absentes → ligne « 📎 nom » + journal ; simulation sans écriture disque ; fichiers supprimés si l'import échoue. |
| 2026-12-14 | E12-6 | PWA installable (vite-plugin-pwa comme tikka.io) : manifeste FR, icônes 192/512/maskable + apple-touch, service worker qui ne précache que le shell (jamais /api ni /uploads), mise à jour auto ; nginx : sw.js/manifest/index.html sans cache, assets immuables. |
| 2026-12-14 | E1-6 | Réclamation des auteurs importés : liste admin + lien signé (jeton à usage dédié, refusé comme jeton d'accès ; pas de SMTP → lien à transmettre), page /reclamer : inscription qui reprend l'auteur, ou fusion dans un compte existant (messages, réactions, membres, épingles, mentions réécrites). Vérifié dans le navigateur. |
| 2026-12-14 | Ops | Déploiement : `.env` de prod généré (clé JWT aléatoire) et mot de passe admin aléatoire au premier déploiement (`SEED_ADMIN_PASSWORD`). |

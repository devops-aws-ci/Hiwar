# Import d'anciens messages

Hiwar peut être alimenté avec un historique existant. **Les dates de
création et de modification d'origine sont conservées** : un message de 2019
s'affiche en 2019, à sa place chronologique, avec un badge « importé ».

- Écran : *Administration de l'espace → Import d'historique* (admins).
- API : `POST /api/workspaces/{id}/imports` (multipart : `file`, `format`
  optionnel, `dry_run`).
- CLI (gros volumes, sans limite de taille HTTP) :
  `cd backend && python3 scripts/import_messages.py --workspace <slug> --as <email admin> --file <fichier> [--dry-run]`

## Garanties

| Règle | Détail |
|---|---|
| Dates d'origine | `created_at`, `updated_at`, `edited_at` repris tels quels (convertis en UTC). Sans fuseau → UTC. |
| Ordre | Les messages sont toujours triés par `(created_at, id)`, jamais par id. |
| Idempotence | Chaque message porte un `external_id` (id d'origine, `slack:<ts>`, ou empreinte `sha1:` de auteur + date + contenu). Réimporter le même fichier n'ajoute rien (`messages_skipped`). |
| Simulation | `dry_run` exécute tout l'import puis l'annule : compteurs exacts, aucune écriture (seule une ligne de journal `dry_run`). |
| Auteurs | Associés par email aux comptes existants ; sinon créés comme **utilisateurs importés** (sans mot de passe, non connectables) et ajoutés à l'espace. En s'inscrivant avec le même email, la personne **récupère** son historique. |
| Canaux | Créés s'ils n'existent pas (nom normalisé) ; sinon les messages sont ajoutés au canal existant. Les DM sont retrouvés/créés par participants. |
| Non-lus | L'historique importé n'est jamais compté comme non lu. |
| Fils | Les réponses sont rattachées à leur parent (`reply_count`, `last_reply_at` recalculés). Parent introuvable → importé comme message principal + avertissement. |
| Erreurs | Une ligne invalide est ignorée et listée dans le journal ; un fichier illisible est refusé (rien n'est écrit). |

Formats de date acceptés : ISO 8601 (`2019-03-04T09:15:00+01:00`,
`2019-03-04T08:15:00Z`, `2019-03-04 08:15`), français (`04/03/2019 18:00`,
`04/03/2019`), epoch en secondes ou millisecondes, `ts` Slack.

## 1. JSON natif Hiwar (`.json`)

Exemple complet : [`exemples/import-exemple.json`](exemples/import-exemple.json).

```json
{
  "users": [{ "key": "zoe", "email": "zoe@exemple.fr", "display_name": "Zoé" }],
  "channels": [
    {
      "name": "projet-phoenix", "kind": "public", "topic": "…", "members": ["zoe"],
      "messages": [
        {
          "id": "m1", "author": "zoe", "content": "Bonjour <@paul@exemple.fr>",
          "created_at": "2019-03-04T09:15:00+01:00",
          "updated_at": "…", "edited_at": "…",
          "reactions": [{ "emoji": "🎉", "users": ["paul@exemple.fr"] }],
          "replies": [{ "id": "m2", "author": "paul@exemple.fr", "content": "Merci", "created_at": "…" }]
        }
      ]
    },
    { "kind": "dm", "members": ["zoe", "paul@exemple.fr"], "messages": [] }
  ]
}
```

- `kind` : `public` (défaut), `private`, `dm`, `group_dm` (`name` inutile
  pour les DM : les participants sont `members` + auteurs).
- `author` : une `key` de `users`, ou un email. `author_name` sert de nom
  affiché si l'auteur est inconnu.
- Fils : `replies` imbriquées, ou `thread_id` = `id` du parent.
- Mentions : `<@email>` ou `<@key>`, converties en mentions Hiwar.

## 2. CSV (`.csv`)

Une ligne = un message. Séparateur `,` `;` ou tabulation (détecté), UTF-8
(BOM accepté) ou Latin-1. Exemple : [`exemples/import-exemple.csv`](exemples/import-exemple.csv).

| Colonne | Obligatoire | Description |
|---|---|---|
| `channel` | oui | nom du canal (`#` facultatif) |
| `author_email` | oui | email de l'auteur |
| `content` | oui | texte |
| `created_at` | oui | date de création d'origine |
| `author_name` | non | nom affiché si l'auteur est créé |
| `updated_at`, `edited_at` | non | dates de modification d'origine |
| `external_id` | non | id d'origine (sinon empreinte) |
| `parent_external_id` | non | `external_id` du message parent (fil) |
| `channel_kind` | non | `public` (défaut) ou `private` |

## 3. Export Slack (`.zip`)

L'archive produite par *Paramètres de l'espace Slack → Importer/Exporter
des données → Exporter*, telle quelle : `users.json`, `channels.json`,
`groups.json`, `dms.json`, `mpims.json` et un dossier par conversation.

- `ts` → `created_at` ; `edited.ts` → `edited_at` / `updated_at` ;
  `thread_ts` → fils ; réactions (`+1` → 👍…, noms inconnus gardés en
  `:nom:`).
- `<@U123>` → mention Hiwar, `<#C1|dev>` → `#dev`, liens `<url|texte>` →
  `texte (url)`.
- Événements système (arrivées/départs, changements de sujet…) ignorés ;
  messages de bots importés sous un auteur « bot » ; les fichiers sont
  signalés par une ligne `📎 nom` (contenu non importé — backlog E9-10).

**Pièces jointes** : si l'archive contient les fichiers (`__uploads/<id
fichier>/<nom>`, ou tout dossier nommé par l'identifiant Slack `F…`), ils
deviennent de vraies pièces jointes (date = date d'origine du message,
auteur = auteur du message). Les fichiers absents de l'archive, vides, trop
volumineux (`MAX_UPLOAD_SIZE_MB`) ou d'un type refusé (`.html`, `.svg`,
`.js`…) restent visibles sous forme de ligne « 📎 nom » et sont listés dans le
journal. Une simulation compte les pièces jointes sans rien écrire sur le disque.

## Export (aller-retour)

`GET /api/channels/{id}/export` (bouton « Exporter (JSON) » dans les détails
du canal) produit un fichier au **format JSON natif** ci-dessus : dates
d'origine, éditions, fils (`replies`), réactions et mentions (réécrites en
`<@email>`). Ce fichier se ré-importe tel quel dans un autre espace, sans
perte ; ré-importé dans le même canal, il est ignoré (idempotence par `id`).

## Réclamer un auteur importé

Les auteurs d'un historique importé sont des comptes **sans mot de passe**.
Pour qu'une personne récupère ses anciens messages :

- si l'import connaissait son **email réel**, il suffit qu'elle s'inscrive
  avec cet email ;
- sinon (export Slack sans email, bots…), un admin ouvre *Administration →
  Auteurs importés* et copie un **lien de réclamation** (`/reclamer?jeton=…`,
  valable 14 jours) qu'il lui transmet. Sur ce lien, elle **crée son compte**
  (l'auteur importé devient son compte, avec l'email de son choix) ou, si elle
  a déjà un compte, se connecte et **rattache** l'historique : messages,
  réactions, épingles, conversations et mentions (`<@id>` réécrits) lui sont
  transférés, puis l'auteur importé est supprimé. Les dates d'origine ne
  changent pas.

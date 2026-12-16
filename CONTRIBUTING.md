# Règles de travail

## Le tableau
- Toutes les tâches sont dans le projet GitHub **ft_transcendence**.
- Avant de coder, prends une tâche dans **Ready**, assigne-toi et passe-la en **In progress**.
- Une seule tâche en cours par personne.

## Les branches
- `main` : version stable. Seul l'admin du dépôt y fusionne `dev`, par Pull Request.
- `dev` : branche de travail commune (branche par défaut). On n'y pousse jamais directement.
- Pour chaque tâche, crée une branche depuis `dev`, nommée `type/description-courte` :
  - `feat/login-form`
  - `fix/ws-reconnect`
  - `docs/readme-modules`
- Quand la tâche est finie, ouvre une Pull Request vers `dev`. Un autre membre doit l'approuver avant la fusion.

## Les commits
Format : `type: description en anglais`
- `feat:` nouvelle fonctionnalité
- `fix:` correction de bug
- `docs:` documentation
- `refactor:` réorganisation du code sans changer le comportement
- `chore:` configuration, dépendances, Docker...

Exemple : `feat: add signup form validation`

## Les Pull Requests
- Une PR par tâche. Dans la description, écris `Closes #numéro` pour fermer l'issue automatiquement.
- Au moins une relecture par un autre membre avant de fusionner.
- La personne qui relit doit comprendre le code : c'est aussi la préparation de la soutenance.

## Priorités
- **Urgent** : bloque d'autres tâches
- **High** : partie obligatoire
- **Medium** : module
- **Low** : bonus

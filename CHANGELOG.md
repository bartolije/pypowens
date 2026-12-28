# Changelog

All notable changes to this project. Format loosely based on
[Keep a Changelog](https://keepachangelog.com/); versions follow the library
(`src/pypowens`), the bundled app being versionless.

## [0.2.0] — unreleased

### 28/12/2026 — pagination incomplète signalée, HTTPS exigé

#### Changed
- **Lib : une liste paginée qui ne peut pas être lue jusqu'au bout lève
  `PowensPaginationError`** (lien répété ou inutilisable, trop de pages, page sans
  sa liste, première comprise) au lieu de rendre un résultat partiel ou vide.
  `list_accounts`, `list_connectors` et `list_categories` suivent désormais les pages.
  Seul un `_links` ou un `next` absent ou nul termine une liste, pas `false`, `0` ou `[]`.
- **Lib : HTTPS exigé** (sauf boucle locale) ; un lien de page doit garder le même
  schéma et le même hôte.

### 23/10/2026 — « Reprendre » BoursoBank finissait sur un 502

#### Fixed
- **« Reprendre » sur BoursoBank aboutissait à la page 502 de Cloudflare.**
  La connexion est en `webauthRequired`, mais contrairement à Sumeria, Powens
  ne range aucun lien dans `error_message` (« Token not found or expired. The
  connection must be updated », sans `expire`). La route réclamait un lien neuf
  (PUT, plus de 30 s avec la relance), n'en trouvait toujours pas et répondait
  502. Un connecteur en webauth qui ne publie pas de lien passe désormais
  directement par le Webview « reconnect », sans PUT. Un lien qu'on n'arrive
  pas à régénérer mène aussi au Webview plutôt qu'à une impasse.
- **Les erreurs Powens répondent 503 et non plus 502.** Derrière Cloudflare,
  un 502 de l'origine est remplacé par la page de Cloudflare, et la page de
  diagnostic de l'app n'était jamais affichée.

### 23/10/2026 — connexion en deux pages pour l'autofill ProtonPass

#### Fixed
- **ProtonPass ne remplissait que le code**, jamais l'identifiant ni le mot de
  passe. Son détecteur (`@protontech/autofill`, rejoué dans Chrome sans tête)
  classe le formulaire unique identifiant + mot de passe + code en `noop`
  (score « login » nul, mot de passe non détecté) ; sans le champ code, le même
  formulaire sort « login ». Le code passe donc sur sa propre page,
  `/connexion/code` : ProtonPass remplit la première et propose le TOTP de la
  même entrée sur la seconde.
  - le mot de passe mène **toujours** à la page du code, juste ou faux : le
    verdict reste côté serveur (cookie `pf_mfa` = identifiant aléatoire, 5 min,
    un seul essai de code), un refus ne dit toujours pas quel facteur a échoué ;
  - chaque passage par la page du mot de passe compte au frein jusqu'à une
    connexion complète, pour que le compteur ne trahisse pas un bon mot de
    passe ; chaque essai de code coûte toujours une tentative ;
  - sans second facteur, la connexion reste sur une seule page.

### 04/09/2026 — second facteur, sessions révocables, freins non contournables

Six durcissements de l'authentification, portés de l'audit mené sur
`suivi-location` et vérifiés ici en lançant l'app en local (parcours complet en
`curl`, y compris les contournements). L'enjeu : cette app donne accès à
l'ensemble des comptes bancaires, le mot de passe seul ne suffit pas.

#### Added
- **Second facteur TOTP** (`app/totp.py`), activé par `APP_TOTP_SECRET` (base32,
  vide = inchangé). RFC 6238 sans dépendance nouvelle, SHA1 6 chiffres / 30 s,
  vérifié sur les **six vecteurs de test de la RFC** — donc interopérable avec
  ProtonPass, Google Authenticator, Aegis. Le champ « Code d'authentification »
  n'apparaît que si le MFA est actif, en `autocomplete="one-time-code"`.
  - **anti-rejeu** : le pas de temps consommé est mémorisé (`app_meta`, écriture
    conditionnelle en une instruction, donc pas de course), un code ne sert
    qu'une fois dans sa fenêtre de trente secondes ;
  - **fail-closed** : un secret illisible refuse toutes les connexions (WARNING
    au démarrage) au lieu de lever une 500 ; sans base, le rejeu étant
    invérifiable, la connexion est refusée aussi ;
  - message d'erreur identique pour un mot de passe faux et un code faux : les
    distinguer dirait à l'attaquant qu'il ne reste que six chiffres à trouver.
- **`APP_API_TOKEN`** : porte des appels non interactifs (`Authorization:
  Bearer`, ou en place du mot de passe dans un `curl -u`). Nécessaire dès que le
  MFA est actif, puisqu'un script ne peut pas produire de code.
- **`app_meta`** : ancrage serveur de l'authentification (génération de session,
  compteur TOTP), en base pour qu'un redémarrage ne rouvre rien.
- **`scripts/setup_mfa.py`** : génère le secret, affiche l'URI `otpauth://`, et
  pose les trois variables dans `.env` et/ou sur Railway (`--disable` pour
  revenir en arrière, `--token-only`, `--garder-clef-session`).
- **Frein par compte** (40 échecs / 30 min, toutes adresses confondues) en plus
  du frein par client : une force brute répartie sur des centaines d'adresses ne
  déclenche jamais le premier seuil, mais bien celui-ci.
- **HSTS** (deux ans, sous-domaines) et **CSP** stricte (`script-src 'self'` —
  rien n'est chargé d'ailleurs, polices et htmx étant auto-hébergés).
- `APP_SESSION_MAX_AGE_HOURS`, pour assouplir sciemment la durée de session.

#### Fixed
- **Le frein anti-force-brute se contournait par un en-tête.** `_client_key`
  prenait l'entrée **gauche** de `X-Forwarded-For`, que le client écrit
  lui-même : la changer à chaque requête repartait de zéro, et le frein ne
  freinait rien. Priorité désormais à `CF-Connecting-IP` (posé par Cloudflare,
  qui écrase ce que le client envoie), repli sur la **dernière** entrée du XFF
  (celle du relais), puis la socket.
- **La déconnexion était cosmétique** : elle oubliait le cookie côté navigateur,
  mais le jeton restait valable pour qui en détenait une copie. Le cookie porte
  maintenant la génération sous laquelle il a été émis ; la déconnexion
  l'incrémente et invalide d'un coup tout cookie antérieur — sans rotation du
  mot de passe. Durée de session ramenée de 7 jours à 24 heures.
- **Un mot de passe devinable rendait tout le reste inutile** : c'est lui qui
  sert de graine à la signature des cookies, donc le forcer hors ligne permettait
  d'en **forger** un et d'entrer sans jamais voir le second facteur. Plancher
  imposé au démarrage (24 caractères, 8 distincts) sur la graine réellement
  utilisée — `APP_SESSION_SECRET` si elle est posée, le mot de passe sinon.
- **Le contrôle anti-CSRF ne couvrait que `POST`** et s'exécutait *après*
  l'authentification (un refus cross-site ressortait en 303 vers la page de
  connexion, indistinguable d'une visite ordinaire). Il porte désormais sur
  toute méthode mutante, passe **avant** l'authentification, et compare la seule
  en-tête `Origin` (le `Referer`, légitimement absent ou réécrit, produisait des
  refus faux).
- Le masquage des montants quittait le HTML pour `static/boot.js` : un `<script>`
  inline était le dernier obstacle à une CSP sans `unsafe-inline` sur les scripts.

#### Changed
- `Authorization: Basic` avec le mot de passe n'est **plus accepté** quand le MFA
  est actif : l'accepter aurait rendu le second facteur décoratif, puisqu'il
  n'est demandé qu'au formulaire. Le 401 nomme `APP_API_TOKEN` — sans quoi la
  panne se lit « 401 » et rien d'autre.
- `scripts/backup-prod.sh` préfère `APP_API_TOKEN` et avertit quand il retombe
  sur le mot de passe.

#### Tests
- `tests/test_totp.py` (29) : les six vecteurs de la RFC, la tolérance d'un pas,
  les formats refusés, un secret recopié salement.
- `tests/test_mfa.py` (21) : les deux facteurs, le rejeu, le fail-closed, et
  surtout les portes de service (Basic refusé, jeton accepté sous ses deux
  formes, jeton court ignoré, jeton qui n'ouvre pas de session).
- `tests/test_security_hardening.py` (31) : chaque test nomme la faille qu'il
  ferme — XFF forgé, attaque répartie, cookie rejoué après déconnexion, graine
  faible, login CSRF, en-têtes.
- Suite complète : 544 → **625 verts**.

### 04/09/2026 — une vraie page de connexion à la place du HTTP Basic

#### Added
- **`/connexion`** : formulaire classique (`username` / `current-password`, avec
  les `autocomplete` et les `label` qu'attendent les gestionnaires de mots de
  passe — la fenêtre système du Basic, elle, ne se laissait pas remplir), qui
  pose un **cookie de session signé** HMAC-SHA256 (sept jours, `HttpOnly`,
  `SameSite=Lax`, `Secure` dès que le proxy annonce HTTPS). Signature écrite sur
  la bibliothèque standard : pas de dépendance de plus dans l'image.
- **Bouton « Déconnexion »** dans la barre latérale : Basic n'en offrait aucun.
- `APP_SESSION_SECRET`, optionnelle : à défaut, la clé est dérivée des
  identifiants, ce qui évite une variable de plus et fait de tout changement de
  mot de passe une déconnexion générale.

#### Changed
- Un navigateur ne reçoit **plus jamais** le défi `WWW-Authenticate` (c'est lui
  qui ouvre la fenêtre système) : il est redirigé vers la page de connexion, et
  ramené ensuite sur la page qu'il demandait. Les requêtes htmx reçoivent un
  `HX-Redirect`.
- `Authorization: Basic` reste **accepté** pour les scripts et `curl`
  (`scripts/backup-prod.sh` continue de tirer la base sans changement), et
  déclenche toujours le verrouillage après dix échecs — désormais partagé avec
  le formulaire.
- Les statiques (feuille de style, police, icône) sont servis sans
  authentification, faute de quoi la page de connexion s'afficherait nue.

### 04/09/2026 — la réintégration d'un compte devient permanente, et rapide

#### Added
- **Épingle de réintégration** (`account_pin`) : le bouton « Réintégrer » du
  bandeau épingle l'identité STABLE du compte (IBAN, sinon connexion + nom —
  pas son id, que Powens régénère). Dès que le bandeau voit un compte désactivé
  dont l'identité est épinglée, il le réintègre tout seul (au plus une tentative
  par heure si Powens refuse). La page Réglages liste les épingles et permet de
  les oublier.

- **Sauvegarde hors site** : `GET /sauvegarde.db` (authentifié) rend une copie
  cohérente de la base ; `scripts/backup-prod.sh` la télécharge, vérifie son
  intégrité et garde 90 jours ; `scripts/fr.jbartoli.powens-backup.plist` pour
  l'automatiser sur un Mac. L'historique des soldes n'existait que sur le
  volume de l'hébergeur, copies quotidiennes comprises.

- **Épingler depuis Réglages** sans attendre une désactivation (liste des comptes
  connus, désactivés compris — réintégration immédiate le cas échéant), et
  réintégration des comptes épinglés au DÉBUT de chaque passe du collecteur,
  avant le relevé des soldes.

#### Changed
- Réintégrer ne vide plus TOUT le cache : les listes de comptes sont rechargées,
  l'historique et les investissements sont servis tels quels et rafraîchis en
  fond (`data.invalidate` / `data.expire`). La page suivante attendait quatre à
  cinq secondes de rechargements Powens enchaînés.
- `/patrimoine` demande comptes et connexions en parallèle.

### Performance du 03/09/2026 — plus jamais d'attente Powens sur une page

Mesuré en local sur un jeu gonflé (12 comptes, 5 300 opérations, 22 000 soldes
et 20 000 valorisations archivés), l'app réelle branchée sur un faux client :
la somme des treize routes GET passe de 173 à 59 ms (p50, cache chaud). Mais
l'essentiel se joue sur le réseau, que ce banc ne mesure pas : voir le premier
point.

#### Changed
- **Cache « périmé servi, rafraîchi en fond »** (`data._cached`) : une entrée
  dont le TTL était dépassé se rechargeait EN LIGNE — la page attendait Powens,
  deux secondes pour l'historique des transactions toutes les cinq minutes, un
  aller-retour pour comptes et connexions toutes les deux minutes (le bandeau
  de santé les lit sur chaque page). La valeur périmée est désormais rendue
  tout de suite et remplacée par une tâche de fond ; au-delà d'une heure de
  péremption (`STALE_GRACE`) le chargement redevient bloquant, pour que Powens
  indisponible finisse par se voir. `ttl <= 0` recharge toujours.
- **Collecteur** : les historiques de lignes de titres sont demandés quatre par
  quatre au lieu d'un par un ; copie de sûreté, yfinance (réseau synchrone) et
  notification tournent dans un thread — la passe planifiée ne fige plus le
  processus web.
- **HTTP** : réponses compressées (gzip), statiques versionnés mis en cache un
  an (`immutable`), pages HTML en `no-store`, en-têtes `nosniff`,
  `X-Frame-Options`, `Referrer-Policy` ; documentation OpenAPI fermée.
- **Store** : les séries de soldes (`_per_account_series`) et les
  valorisations (`investment_values`) sont mémorisées tant que leur table ne
  change pas (clé : nombre de lignes et plus grand rowid — `INSERT OR REPLACE`
  en attribue un nouveau ; `remap_account` invalide). `/` et `/patrimoine`
  passent de 33 à 5 ms, `/performance` de 15 à 5 ms.
- **Calculs dérivés** (`data.derived`) : la détection des séries récurrentes
  n'est refaite que quand le cache Powens change (toute écriture ou vidage
  incrémente une génération). `/abonnements` : 12 → 3 ms, `/analyse` : 17 → 10 ms.
- `/comptes` : le mois de chaque opération n'est plus calculé deux fois pour
  toutes les opérations (13 → 8 ms).
- Préchauffage et bandeau de santé demandent leurs ressources en parallèle.

### Déploiement du 13/08/2026 — l'app peut quitter le poste de travail

Voir [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md). Rien ne change en local : toutes
les nouveautés sont inertes tant que leur variable n'est pas posée.

#### Added
- **Persistance sur volume** : `.powens_finance.db` et `.powens_state.json`
  suivent `APP_DATA_DIR`, sinon `RAILWAY_VOLUME_MOUNT_PATH` (injectée dès qu'un
  volume est attaché), sinon la racine du dépôt. Sans cela un redéploiement
  perdait l'historique des soldes *et* le token — ce dernier faisant créer un
  nouvel utilisateur Powens, donc un compte sans aucune banque connectée.
- **Authentification HTTP Basic** (`APP_AUTH_USER`/`APP_AUTH_PASSWORD`, module
  `app/auth.py`) : comparaison à temps constant, et verrouillage progressif d'un
  client après 10 échecs, Basic n'opposant rien à la force brute. `/health`,
  sondé par l'hébergeur, y échappe.
- **Collecte planifiée dans le processus web** (`APP_COLLECT_EVERY_HOURS`,
  `collector.scheduled`) : un volume ne se montant que sur un service, un « cron
  job » voisin n'aurait pas vu la base.
- **Notification par webhook** (`APP_NOTIFY_URL`, `APP_NOTIFY_TOKEN`) : POST JSON
  `{title, message}`, pour Home Assistant, Gotify ou ntfy. La notification macOS
  ne prévenait personne sur un serveur — or une connexion tombée non vue coûte
  autant de jours de soldes.
- `Dockerfile`, `.dockerignore` et `railway.json` ; `PORT` est lu quand
  `APP_PORT` est absent, comme l'imposent la plupart des hébergeurs.

#### Fixed
- **`redirect_uri` suit le domaine public** (`APP_PUBLIC_URL`, sinon
  `RAILWAY_PUBLIC_DOMAIN`) : il était bâti sur `host:port`, soit `0.0.0.0` dans
  un conteneur — une adresse de retour inutilisable pour la banque.
- **Le contrôle CSRF ne dépend plus de `APP_ALLOW_REMOTE`** : il se désactivait
  précisément là où il devenait nécessaire. Le navigateur rejouant tout seul les
  identifiants Basic sur une requête cross-site, l'authentification ne l'a jamais
  remplacé. L'origine est désormais comparée à celle de la page.
- `python -m app` n'ouvre plus de navigateur quand il écoute au-delà de la
  loopback.

### Audit du 12/08/2026 (résumé — le détail est dans les six commits d'implémentation)

#### Library — breaking-ish
- **Les retries ne rejouent plus les POST non idempotents** : un timeout sur
  `POST /auth/init` pouvait créer des utilisateurs Powens en double
  (facturables) ; un rejeu de `/auth/token/access` brûle un code à usage
  unique. Un 429 reste rejouable partout ; 5xx/réseau seulement sur
  GET/HEAD/PUT/DELETE. `Retry-After` est plafonné à 60 s, avec ±20 % de jitter.
- **La pagination refuse un `_links.next` hors de l'hôte de l'API** (le bearer
  permanent y serait attaché) et journalise ses troncatures (`MAX_PAGES`).
- `yfinance` sort des dépendances du wheel (extra `[app]`) : la lib ne dépend
  que de `httpx`.

#### Library — fixed/added
- `_parse_decimal` rejette `NaN`/`Infinity` (un seul NaN rendait toute somme
  NaN, silencieusement). `AuthToken.access_token` est masqué du `repr`.
- `build_webview_url` : `extra` ne peut plus écraser `client_id`/`redirect_uri`/
  `code` ; `domain` dérivé via `urlsplit`.
- `iter_transactions`/`list_transactions` acceptent `account_id` (endpoint par
  compte) ; `max_transactions` plafonne la taille de page demandée.
- Logger `pypowens` (retries, pagination, création d'utilisateur).

#### Application (résumé)
- Données : WAL + busy_timeout, backup quotidien (`.backups/`), état token
  atomique et fail-fast, logging. Chiffres corrigés : `diff_percent` ×100,
  fenêtres d'historique, TWR à VL partielles, moyennes par mois couverts,
  `parse_amount` anglo-saxon. Webview : jeton `state` anti-CSRF + persistance
  du token échangé. Sécurité locale : TrustedHost, refus des POST cross-site,
  police auto-hébergée. Produit : onglet Passifs, alertes d'abonnements
  persistantes avec acquittement, requalification des flux de performance,
  export CSV, navigation mobile, mots-clés de catégorisation en mot entier.

### Library (`pypowens`)

#### Added
- `list_investments()` — security lines held in market/PEA/life-insurance accounts
  (`GET /users/{id}/investments`), with the new `Investment` model.
- `get_client_config()` — the application's own configuration (`GET /clients/{id}`),
  with the new `ClientConfig` model. Its `redirect_uris` is the only way to know why
  the Webview refuses a callback: it reports a mismatch without naming what it wanted.
- `update_connection()` — force a connection refresh instead of waiting for the
  next automatic sync (`PUT /users/{id}/connections/{id}`).
- `list_investment_history()` — dated unit values of a security line
  (`GET /users/{id}/investments/{id}/history`), with the new `InvestmentValue` model.
  The only price history the API exposes, and it only covers the period since the
  connection was created: `min_date` narrows the window, never widens it. Returned
  oldest-first, because a price series is read in the direction of time.
- Automatic retries with exponential backoff on 429 and 5xx responses and on
  network errors, honouring `Retry-After`. Tunable via `max_retries` / `backoff`
  (set `max_retries=0` to opt out).
- `PowensAPIError.retry_after` exposes the header value in seconds.

#### Fixed
- **`build_webview_url()` produced an unusable URL.** The Webview lives at
  `/{lang}/connect`; the built URL omitted the language segment, and
  `webview.powens.com/connect` is answered by a CloudFront 503 (its viewer function
  cannot parse the path). The whole connect flow was therefore unreachable, failing
  in a way that looks like a Powens outage. `lang` is now a parameter (default
  `"en"`), and an empty value falls back rather than emitting a broken path.
- `build_webview_url()` gained `connector_ids` plumbing from the app, so a second,
  already-known bank can be opened directly instead of scrolling the full list, plus
  `flow` / `connection_id` for the Webview's `reconnect` screen.
- Pagination could loop forever if the API echoed the same `_links.next` href;
  repeated hrefs and a `MAX_PAGES` ceiling now stop it.
- `Transaction.date` / `Investment.vdate` annotations shadowed the `date` type,
  breaking type introspection. The library now passes `mypy --strict`.

### Application

#### Added
- **Readable-at-work defaults.** Amounts are **masked by default** (only an opt-out
  is persisted, applied before first paint so nothing flashes on screen), and net
  worth is no longer the landing page: `/patrimoine` is the last tab.
- **New default page** `/` — the current accounts (checking/card only, base currency
  totalled) followed by the **spending history by date**: one block per day with its
  own total, a type badge per line, and month / type / debits-or-all filters. Internal
  transfers are listed but never counted. Falls back to the last month with operations
  so the page is never empty on the 1st.
- **Subscriptions grouped by expense type**, with a €/month and €/year subtotal per
  type, the price history of each series (drift since the first charge + trend line),
  the payment rail (SEPA mandate vs card) and an "en sommeil" badge for series that
  stopped being debited — those stop counting towards the monthly commitment.
- `is_subscription()` / `detect_subscriptions()` — a strict pass over
  `detect_recurring()`. On real statements the permissive detector reported 82
  "subscriptions", mostly supermarket and fuel runs that cluster by amount; the strict
  pass keeps 18 actual contracts. A SEPA mandate qualifies on its own; a card series
  must charge a near-identical amount, and a two-occurrence annual one must fall on its
  anniversary. Everyday-spending types are excluded outright.
- **Expense-type taxonomy** rebuilt for optimisation decisions: energy, bank fees,
  fuel, car and motorbike are now separate types, and cash withdrawals get their own
  (their wording is the dispenser's address, never the word "retrait"). Supermarket
  fuel pumps (`DAC`) are counted as fuel, not groceries.
- **CSV statement import** (`/import`) — a missing or broken connector no longer means
  a missing account. Parses `;`/`,` files with either a Debit/Credit pair or a signed
  Montant column, in UTF-8/CP1252/Latin-1, infers the operation type from the statement
  prefix (`CARTE`, `PRLV`, `ECH`, `RET DAB`…), and merges the rows into every aggregate.
  Rows carry a `(account, date, amount, wording, same-day rank)` fingerprint so
  overlapping exports never duplicate — while genuinely identical same-day operations
  stay two. Imported ids are negative, keeping the positive space to Powens: the two
  sets meet inside exclusion sets (internal transfers, series membership).
  On a real statement this multiplied the tracked monthly commitment sevenfold — the
  mortgage instalment alone being the single largest line, and it was simply missing.
- **Performance page** (`/performance`) — what each investment account actually returned,
  over 1 month to 5 years or since the archive begins. Reports **TWR** (neutralises
  deposits, the only figure comparable to an index) and **MWR** (an XIRR: what *your*
  money earned, given when you paid it in), per account, alongside every holding with its
  cost basis, unit price, unrealized gain and portfolio weight.
  Three lessons the real data taught, each one a wrong-but-plausible figure avoided:
  a **share purchase is not a loss** (counting it as a flow showed −5.4 % on an account
  down 1.1 % — it merely turns cash into securities, hence three flow natures rather than
  a boolean); a **"boost sur versement" is a gift from the insurer, not a deposit**, while
  a sale arrives typed `unknown` with a positive amount, so the wording decides and a
  manual override settles the rest; and a **series covering half a contract yields a
  credible lie** — a capital-guaranteed euro fund showed −0.40 % because only one of its
  two pockets publishes a unit value, so nothing is published below 95 % coverage.
  Cash pockets (`XX-liquidity`) are excluded from that coverage instead of counted as
  gaps, and MWR is withheld under 90 days: annualising a month of market is theatre.
- **Daily collector** (`python -m app.collector`, plus a `launchd` agent via
  `scripts/install-collector.sh`) — archives balance snapshots and unit values.
  It **resumes from the last archived day** rather than assuming it runs daily, so a
  weekly run stays viable and a missed week fills itself in. launchd rather than cron:
  it catches up on wake instead of skipping the slot on a sleeping machine.
- **Statement-to-connector merge.** An imported statement can be *linked* to the Powens
  account a connector eventually started to cover (`imported_account.powens_account_id`,
  set from `/import`). Until now both sources coexisted: the overlapping period counted
  twice in every aggregate, and the balance showed up on two accounts — inflating the
  available total by the account's own balance. A linked statement stops being an account
  of its own, its rows are served under the Powens account id (otherwise the old history
  would fall outside the pages filtered on current accounts), and they are capped at the
  first date the connector actually reports — computed from the Powens operations
  themselves, never entered by hand. Balance snapshots taken while the imported account
  counted for itself are dropped, so the net-worth curve keeps no bump. Linking mutates
  no operation: picking the wrong target is fixed by changing it, and unlinking gives the
  imported account its autonomy back.
- `loan_repayment` counts as a subscription rail: a mortgage instalment is a fixed
  contractual monthly commitment, usually the largest line of the list.
- **Local store** (SQLite, gitignored): daily balance snapshots, category
  overrides and recurring-series state.
- **Net-worth curve** on the recap, computed from recorded snapshots — the
  variation badge now compares against a real previous reading.
- **Drill-down** page (`/transactions?label=…`): every operation behind a merchant
  key, its monthly totals, and the form to override its category.
- **Change alerts** on `/abonnements`: newly appeared series and price increases
  (with the previous amount), based on the stored series state.
- **Investment lines** on the recap, with unrealized gain/loss.
- **Per-connection "Synchroniser"** button.
- `/connect` preflights its `redirect_uri` against the whitelist and, when absent,
  renders the value to declare and the ones currently declared instead of dead-ending
  on a Powens error page. It fails open, so a diagnostic never blocks the flow.
- `/connect?connector_id=…` opens the Webview straight on one bank.
- `/reconnecter/{id}` sends the user back through the Webview to finish a connection
  stuck in `webauthRequired` (the bank is waiting on *them*). Such connections now
  offer that instead of "Synchroniser", which could never clear the state.
- Error pages for expired tokens (with a single automatic renewal + replay),
  rate limiting, and upstream API failures — these used to be raw 500s.
- Guard refusing to bind a non-loopback `APP_HOST` without `APP_ALLOW_REMOTE=1`,
  since the app has no authentication.
- `APP_BASE_CURRENCY`, `APP_DB_PATH` settings.

#### Fixed
- **Net worth summed accounts across currencies.** Only accounts in
  `APP_BASE_CURRENCY` are totalled; others are listed separately and excluded.
- **Debt was charted as a positive share of wealth.** Connecting a mortgage put a
  −256 k€ loan into the repartition donut, which takes absolute values, as a "25 %
  slice" — and gave it a negative allocation bar, rendered zero-width. The donut now
  covers assets only, with total assets and total debt stated next to the (unchanged,
  correctly netted) net worth.
- **`/analyse` mixed two windows**: tiles covered 12 months while the category
  breakdown and the recurring split covered the whole history. Everything now
  uses the same window, stated on the page.
- **Recurring vs one-off** was an estimate (`average − sum of €/month`) clamped at
  zero. It is now an exact split of observed spending, via the transaction ids of
  each detected series; the contractual commitment is shown as its own figure.
- Forecast (`coming`) transactions were counted as real spending.
- The transaction history was re-downloaded once per requested window and never
  evicted; a single history is now fetched for the widest window and filtered in
  memory.
- The Webview callback ignored its return parameters — a failed or abandoned
  connection looked like a success. Errors are reported and an authorization
  `code` is exchanged. Parameters are now read off the query string instead of being
  declared as typed arguments: Powens varies what it sends, and a declared
  `connection_id: int` turned an empty `?connection_id=` into a 422 that reads as
  "the redirect is broken". A return carrying neither an id, a code nor an error now
  renders a diagnostic page listing what did arrive, and naming the `redirect_uri`
  to whitelist in the console.
- "Mask amounts" left every figure inside the SVG charts (bar labels, donut
  legend and centre, hover tooltips) readable — and, since tooltips quoting an amount
  live in a `title` attribute that CSS cannot blur, those now only become real tooltips
  once amounts are revealed.
- **`CARTE 22/07 MERCHANT` wordings grouped by date, not by merchant.** Statement exports
  label card payments that way (Powens strips it), so the merchant key came out as
  "CARTE 22 07" and every card payment of the same day merged into one series.
- **Variable-amount mandates were listed several times.** Amount clustering splits a toll
  or usage-based account into thin series, and a two-point series scores maximum
  confidence (a single interval has zero variance), so one contract appeared four times.
  Two-occurrence offcuts are dropped when the same merchant also yields a longer series —
  a genuine second contract with the same biller (two energy meters) is itself long.

#### Changed
- Default history window 24 → 36 months, so yearly and biennial series have
  enough occurrences to be detected.
- Tabler is vendored locally instead of loaded from a CDN; its unused JS bundle
  and icon font are no longer requested.
- Personal merchant names left the versioned rules: they belong in
  `categories.local.json` (gitignored, see `categories.local.example.json`).
- Test suite: 25 → 99 tests, now covering routes, the store, enrichment, label
  grouping and robustness. CI runs lint, `mypy --strict` and tests on 3.11–3.13.

## [0.1.0] — 2026-07-05

First release: OAuth2 auth, connectors, connections, accounts, transactions with
pagination, plus the local FastAPI app (recap, subscriptions, analysis).

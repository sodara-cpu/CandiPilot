// Textes légaux de CandiPilot (français et anglais). Version : 29 novembre 2026.
// Éditeur : Christian SODARA. À mettre à jour si l'éditeur change de statut (entreprise, SIRET, adresse).
window.LEGAL = {
  updated: { fr: "29 novembre 2026", en: "29 November 2026" },
  fr: {
    "mentions-legales": {
      title: "Mentions légales",
      html: `
<h2>Éditeur du site</h2>
<p>CandiPilot est édité par <b>Christian SODARA</b>, personne physique.<br>
Contact : <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a></p>
<p>Directeur de la publication : Christian SODARA.</p>

<h2>Hébergement</h2>
<p>Le site et l'application sont hébergés par <b>Render Services, Inc.</b>, 525 Brannan Street, Suite 300,
San Francisco, CA 94107, États-Unis (<a href="https://render.com" target="_blank" rel="noopener">render.com</a>).<br>
La base de données est hébergée par <b>Neon, Inc.</b> (<a href="https://neon.tech" target="_blank" rel="noopener">neon.tech</a>).</p>

<h2>Propriété intellectuelle</h2>
<p>Le nom CandiPilot, l'interface, les textes et le code du site appartiennent à leur éditeur, sauf mention contraire.
Les documents que tu déposes (CV, lettres, réponses) restent ta propriété : tu accordes seulement à CandiPilot le droit
de les utiliser pour préparer et envoyer tes candidatures.</p>

<h2>Signaler un contenu ou un problème</h2>
<p>Écris à <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>. Une réponse est apportée dans les meilleurs délais.</p>

<h2>Documents liés</h2>
<p><a href="#/conditions">Conditions d'utilisation</a> et <a href="#/confidentialite">politique de confidentialité</a>.</p>`,
    },
    confidentialite: {
      title: "Politique de confidentialité",
      html: `
<p>Cette page explique quelles données CandiPilot traite, pourquoi, avec qui elles sont partagées et comment exercer tes droits,
conformément au Règlement général sur la protection des données (RGPD) et à la loi Informatique et Libertés.</p>

<h2>Responsable du traitement</h2>
<p>Christian SODARA, éditeur de CandiPilot. Contact : <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>.</p>

<h2>Données traitées</h2>
<ul>
<li><b>Compte</b> : adresse e-mail de connexion, mot de passe (enregistré uniquement sous forme chiffrée irréversible), langue choisie.</li>
<li><b>Profil</b> : prénom, nom, e-mail de candidature, téléphone, ville, profil LinkedIn, disponibilité, lettre de référence.</li>
<li><b>Documents</b> : ton CV de référence, les CV adaptés et les lettres préparées pour chaque offre.</li>
<li><b>Recherche</b> : métiers, lieux, contrats, exclusions, date de début, exigence, réponses mémorisées aux questions des formulaires.</li>
<li><b>Candidatures</b> : offres trouvées et leur analyse, statut de chaque candidature, preuve d'envoi (texte et capture de la page de confirmation), historique des actions.</li>
<li><b>Données techniques</b> : sessions de connexion (date de création et de dernière activité), version de l'extension.</li>
</ul>
<p><b>CandiPilot ne collecte jamais tes mots de passe des sites d'emploi</b> : tu les saisis toi-même. CandiPilot ne collecte aucune donnée
de navigation en dehors des onglets qu'il ouvre pour postuler.</p>

<h2>Pourquoi et sur quelle base</h2>
<ul>
<li><b>Fournir le service</b> (trouver des offres, préparer et envoyer les candidatures que tu autorises, te prévenir) : exécution du contrat (article 6.1.b du RGPD).</li>
<li><b>Sécurité</b> (limiter les tentatives de connexion, journal des actions, expiration des sessions) : intérêt légitime (article 6.1.f).</li>
<li><b>Suivi dans ta Google Sheet</b>, si tu la connectes : ton choix, retirable à tout moment en effaçant l'adresse dans les réglages.</li>
</ul>
<p>Tes données ne sont ni vendues, ni louées, ni utilisées à des fins publicitaires.</p>

<h2>Destinataires</h2>
<ul>
<li><b>Les employeurs et sites de recrutement</b> auxquels tu postules : uniquement les informations nécessaires à chaque candidature, selon tes autorisations.</li>
<li><b>Render Services, Inc.</b> (hébergement de l'application) et <b>Neon, Inc.</b> (base de données).</li>
<li><b>Anthropic, PBC</b> (modèle Claude) : analyse des offres, adaptation du CV, rédaction des lettres et lecture des formulaires.
Le texte de ton CV, de ton profil, des offres et des pages de candidature lui est transmis pour ces seules tâches.</li>
<li><b>Brevo (Sendinblue SAS)</b> ou ton propre service d'automatisation n8n, pour l'envoi des e-mails, lorsqu'ils sont activés.</li>
<li><b>Google</b>, uniquement si tu connectes ta Google Sheet de suivi : une ligne par candidature confirmée.</li>
<li><b>geo.api.gouv.fr</b> (État français) : les lettres que tu tapes dans un champ « ville », pour proposer les communes.</li>
</ul>

<h2>Transferts hors de l'Union européenne</h2>
<p>Render, Neon et Anthropic sont des sociétés américaines : certaines données peuvent être traitées aux États-Unis. Ces transferts
reposent sur les garanties proposées par ces prestataires (clauses contractuelles types de la Commission européenne et, le cas échéant,
certification au Data Privacy Framework UE–États-Unis).</p>

<h2>Durée de conservation</h2>
<ul>
<li>Tant que ton compte existe. La suppression du compte efface immédiatement et définitivement ton profil, tes documents, tes offres, tes candidatures et leur historique.</li>
<li>Une session de connexion expire après 30 jours sans activité ; un lien de mot de passe après 1 heure ; un lien de confirmation d'adresse après 48 heures.</li>
</ul>

<h2>Tes droits</h2>
<p>Tu peux à tout moment accéder à tes données, les corriger, les effacer, en demander la limitation, t'opposer à un traitement
fondé sur l'intérêt légitime et récupérer tes données dans un format lisible (portabilité).</p>
<ul>
<li><b>Dans l'application</b> : Réglages pour corriger, « Télécharger mes données » et « Supprimer mon compte » dans Réglages, Compte et sécurité.</li>
<li><b>Par e-mail</b> : <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>. Réponse sous un mois au plus.</li>
</ul>
<p>Si tu estimes que tes droits ne sont pas respectés, tu peux adresser une réclamation à la CNIL
(<a href="https://www.cnil.fr" target="_blank" rel="noopener">cnil.fr</a>).</p>

<h2>Cookies et stockage local</h2>
<p>CandiPilot utilise un seul cookie, strictement nécessaire : celui de ta session de connexion (inaccessible aux scripts).
Le navigateur garde aussi localement quelques préférences d'affichage (langue, filtres). Aucun cookie publicitaire ni outil de mesure
d'audience n'est utilisé : aucun consentement n'est donc demandé pour les cookies.</p>

<h2>Sécurité</h2>
<p>Connexion chiffrée (HTTPS), mots de passe chiffrés de façon irréversible, jetons de session stockés sous forme d'empreinte,
cloisonnement strict entre comptes, limitation des tentatives de connexion.</p>

<h2>Modifications</h2>
<p>Cette politique peut évoluer avec le service. En cas de changement important, tu en es informé dans l'application.</p>`,
    },
    conditions: {
      title: "Conditions d'utilisation",
      html: `
<h2>1. Objet</h2>
<p>Ces conditions encadrent l'utilisation de CandiPilot, service édité par Christian SODARA, qui recherche des offres d'emploi
correspondant à tes critères, prépare des candidatures (CV adapté, lettre) et les envoie en ton nom selon les autorisations que tu fixes.
Créer un compte vaut acceptation de ces conditions.</p>

<h2>2. Compte</h2>
<p>Tu dois avoir au moins 16 ans et fournir des informations exactes. Tu es responsable de la confidentialité de ton mot de passe
et de l'utilisation de ton compte. Préviens l'éditeur sans délai en cas d'usage non autorisé.</p>

<h2>3. Fonctionnement et autorisations</h2>
<ul>
<li>Tu choisis ce que CandiPilot peut faire : envoi à ton signal ou automatique, limite par jour, pause, règles par site.</li>
<li>Les candidatures sont envoyées <b>en ton nom</b>, avec les informations de ton profil et de ton CV. Tu restes responsable de leur contenu :
vérifie ton profil, ton CV de référence et tes réponses mémorisées.</li>
<li>CandiPilot n'invente pas d'expérience : un CV adapté ne reprend que des éléments présents dans ton CV d'origine.</li>
<li>CandiPilot ne saisit jamais tes mots de passe des sites d'emploi et ne contourne pas les vérifications anti-robot : ces étapes te reviennent.</li>
<li>L'extension Chrome agit uniquement dans les onglets qu'elle ouvre pour postuler.</li>
</ul>

<h2>4. Sites tiers</h2>
<p>Les sites d'emploi et d'entreprise ont leurs propres conditions. Sur les sites qui encadrent l'automatisation, CandiPilot se limite
par défaut à remplir le formulaire et te laisse l'envoyer. Tu t'engages à respecter les conditions des sites sur lesquels tu postules.</p>

<h2>5. Ce que CandiPilot ne garantit pas</h2>
<p>CandiPilot ne garantit ni l'obtention d'un entretien ou d'un emploi, ni l'exactitude des offres publiées par des tiers, ni l'envoi
de chaque candidature (un site peut changer, être indisponible ou refuser l'automatisation). L'analyse des offres et les textes préparés
sont produits avec l'aide d'une intelligence artificielle et peuvent comporter des erreurs. Chaque envoi confirmé est accompagné de sa preuve ;
un envoi sans confirmation lisible est signalé « à vérifier ».</p>

<h2>6. Disponibilité</h2>
<p>Le service est fourni en l'état, sans garantie de disponibilité permanente. Il peut être interrompu pour maintenance ou en cas
d'indisponibilité d'un prestataire (hébergement, intelligence artificielle).</p>

<h2>7. Usage interdit</h2>
<p>Il est interdit d'utiliser CandiPilot pour envoyer des candidatures au nom d'une autre personne sans son accord, pour transmettre
des informations fausses, ou pour perturber le service ou les sites tiers.</p>

<h2>8. Responsabilité</h2>
<p>Dans les limites autorisées par la loi, l'éditeur n'est pas responsable des dommages indirects liés à l'utilisation du service,
notamment d'une candidature refusée, non reçue ou envoyée avec des informations inexactes fournies par l'utilisateur.</p>

<h2>9. Données personnelles</h2>
<p>Le traitement de tes données est décrit dans la <a href="#/confidentialite">politique de confidentialité</a>.</p>

<h2>10. Durée et résiliation</h2>
<p>Tu peux supprimer ton compte à tout moment depuis Réglages, Compte et sécurité : tes données sont alors effacées. L'éditeur peut
suspendre un compte qui enfreint ces conditions, après t'en avoir informé sauf urgence.</p>

<h2>11. Modifications</h2>
<p>Ces conditions peuvent évoluer. En cas de changement important, tu en es informé dans l'application ; continuer à utiliser le
service vaut acceptation de la nouvelle version.</p>

<h2>12. Droit applicable</h2>
<p>Ces conditions sont soumises au droit français. En cas de litige, une solution amiable est recherchée en priorité ;
à défaut, les tribunaux français sont compétents. Contact : <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>.</p>`,
    },
  },
  en: {
    "mentions-legales": {
      title: "Legal notice",
      html: `
<h2>Publisher</h2>
<p>CandiPilot is published by <b>Christian SODARA</b>, an individual.<br>
Contact: <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a></p>
<p>Publication director: Christian SODARA.</p>

<h2>Hosting</h2>
<p>The website and application are hosted by <b>Render Services, Inc.</b>, 525 Brannan Street, Suite 300,
San Francisco, CA 94107, United States (<a href="https://render.com" target="_blank" rel="noopener">render.com</a>).<br>
The database is hosted by <b>Neon, Inc.</b> (<a href="https://neon.tech" target="_blank" rel="noopener">neon.tech</a>).</p>

<h2>Intellectual property</h2>
<p>The CandiPilot name, interface, texts and code belong to the publisher unless stated otherwise.
The documents you upload (résumé, letters, answers) remain yours: you only grant CandiPilot the right to use them
to prepare and send your applications.</p>

<h2>Report content or a problem</h2>
<p>Write to <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>. You will get an answer as soon as possible.</p>

<h2>Related documents</h2>
<p><a href="#/conditions">Terms of use</a> and <a href="#/confidentialite">privacy policy</a>.</p>`,
    },
    confidentialite: {
      title: "Privacy policy",
      html: `
<p>This page explains which data CandiPilot processes, why, who it is shared with and how to exercise your rights,
under the EU General Data Protection Regulation (GDPR) and the French Data Protection Act.</p>

<h2>Data controller</h2>
<p>Christian SODARA, publisher of CandiPilot. Contact: <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>.</p>

<h2>Data we process</h2>
<ul>
<li><b>Account</b>: sign-in email address, password (stored only as an irreversible hash), chosen language.</li>
<li><b>Profile</b>: first name, last name, application email, phone, city, LinkedIn profile, availability, reference cover letter.</li>
<li><b>Documents</b>: your reference résumé, and the tailored résumés and letters prepared for each job.</li>
<li><b>Search</b>: roles, locations, contract types, exclusions, start date, required match level, saved answers to form questions.</li>
<li><b>Applications</b>: jobs found and their analysis, status of each application, proof of sending (text and screenshot of the confirmation page), action history.</li>
<li><b>Technical data</b>: sign-in sessions (creation and last activity dates), extension version.</li>
</ul>
<p><b>CandiPilot never collects your job-site passwords</b>: you type them yourself. CandiPilot collects no browsing data
outside the tabs it opens to apply.</p>

<h2>Purposes and legal bases</h2>
<ul>
<li><b>Providing the service</b> (finding jobs, preparing and sending the applications you allow, notifying you): performance of the contract (GDPR article 6(1)(b)).</li>
<li><b>Security</b> (limiting sign-in attempts, action log, session expiry): legitimate interest (article 6(1)(f)).</li>
<li><b>Tracking in your Google Sheet</b>, if you connect it: your choice, which you can withdraw at any time by clearing the address in settings.</li>
</ul>
<p>Your data is never sold, rented or used for advertising.</p>

<h2>Recipients</h2>
<ul>
<li><b>Employers and recruitment sites</b> you apply to: only the information needed for each application, according to your permissions.</li>
<li><b>Render Services, Inc.</b> (application hosting) and <b>Neon, Inc.</b> (database).</li>
<li><b>Anthropic, PBC</b> (Claude model): job analysis, résumé tailoring, letter writing and reading application forms.
The text of your résumé, profile, job posts and application pages is sent to it for these tasks only.</li>
<li><b>Brevo (Sendinblue SAS)</b> or your own n8n automation service, to send emails, when enabled.</li>
<li><b>Google</b>, only if you connect your tracking Google Sheet: one row per confirmed application.</li>
<li><b>geo.api.gouv.fr</b> (French government): the letters you type in a “city” field, to suggest towns.</li>
</ul>

<h2>Transfers outside the European Union</h2>
<p>Render, Neon and Anthropic are US companies: some data may be processed in the United States. These transfers rely on the
safeguards offered by these providers (European Commission standard contractual clauses and, where applicable, EU–US Data Privacy
Framework certification).</p>

<h2>Retention</h2>
<ul>
<li>As long as your account exists. Deleting your account immediately and permanently erases your profile, documents, jobs, applications and their history.</li>
<li>A sign-in session expires after 30 days without activity; a password link after 1 hour; an email confirmation link after 48 hours.</li>
</ul>

<h2>Your rights</h2>
<p>You can at any time access, correct and erase your data, ask for restriction, object to processing based on legitimate interest,
and get your data in a readable format (portability).</p>
<ul>
<li><b>In the app</b>: Settings to correct; “Download my data” and “Delete my account” under Settings, Account and security.</li>
<li><b>By email</b>: <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>. Answer within one month at most.</li>
</ul>
<p>If you believe your rights are not respected, you can lodge a complaint with the CNIL, the French data protection authority
(<a href="https://www.cnil.fr" target="_blank" rel="noopener">cnil.fr</a>).</p>

<h2>Cookies and local storage</h2>
<p>CandiPilot uses a single, strictly necessary cookie: your sign-in session (not readable by scripts).
Your browser also keeps a few display preferences locally (language, filters). No advertising cookie or audience measurement tool
is used, so no cookie consent is requested.</p>

<h2>Security</h2>
<p>Encrypted connection (HTTPS), irreversibly hashed passwords, session tokens stored as fingerprints, strict separation between
accounts, limits on sign-in attempts.</p>

<h2>Changes</h2>
<p>This policy may change with the service. In case of a significant change, you will be informed in the app.</p>`,
    },
    conditions: {
      title: "Terms of use",
      html: `
<h2>1. Purpose</h2>
<p>These terms govern the use of CandiPilot, a service published by Christian SODARA, which searches for job offers matching your
criteria, prepares applications (tailored résumé, letter) and sends them on your behalf according to the permissions you set.
Creating an account means you accept these terms.</p>

<h2>2. Account</h2>
<p>You must be at least 16 years old and provide accurate information. You are responsible for keeping your password confidential
and for the use of your account. Tell the publisher without delay about any unauthorised use.</p>

<h2>3. How it works and permissions</h2>
<ul>
<li>You choose what CandiPilot may do: sending on your signal or automatically, daily limit, pause, rules per site.</li>
<li>Applications are sent <b>in your name</b>, with the information from your profile and résumé. You remain responsible for their content:
check your profile, reference résumé and saved answers.</li>
<li>CandiPilot does not invent experience: a tailored résumé only uses items present in your original résumé.</li>
<li>CandiPilot never types your job-site passwords and does not bypass anti-robot checks: those steps are yours.</li>
<li>The Chrome extension acts only in the tabs it opens to apply.</li>
</ul>

<h2>4. Third-party sites</h2>
<p>Job and company sites have their own terms. On sites that restrict automation, CandiPilot by default only fills in the form and lets
you send it. You agree to respect the terms of the sites you apply on.</p>

<h2>5. What CandiPilot does not guarantee</h2>
<p>CandiPilot guarantees neither an interview or a job, nor the accuracy of jobs published by third parties, nor that every application
is sent (a site may change, be unavailable or refuse automation). Job analysis and prepared texts are produced with the help of
artificial intelligence and may contain errors. Each confirmed sending comes with its proof; a sending without a readable confirmation
is flagged “to check”.</p>

<h2>6. Availability</h2>
<p>The service is provided as is, with no guarantee of permanent availability. It may be interrupted for maintenance or when a
provider (hosting, artificial intelligence) is unavailable.</p>

<h2>7. Prohibited use</h2>
<p>You may not use CandiPilot to send applications on behalf of someone else without their consent, to submit false information, or
to disrupt the service or third-party sites.</p>

<h2>8. Liability</h2>
<p>To the extent permitted by law, the publisher is not liable for indirect damage arising from the use of the service, in particular
an application that is rejected, not received, or sent with inaccurate information provided by the user.</p>

<h2>9. Personal data</h2>
<p>How your data is processed is described in the <a href="#/confidentialite">privacy policy</a>.</p>

<h2>10. Term and termination</h2>
<p>You can delete your account at any time from Settings, Account and security: your data is then erased. The publisher may suspend
an account that breaches these terms, after informing you except in an emergency.</p>

<h2>11. Changes</h2>
<p>These terms may change. In case of a significant change, you will be informed in the app; continuing to use the service means you
accept the new version.</p>

<h2>12. Governing law</h2>
<p>These terms are governed by French law. In case of dispute, an amicable solution is sought first; failing that, the French courts
have jurisdiction. Contact: <a href="mailto:christiansodara00@gmail.com">christiansodara00@gmail.com</a>.</p>`,
    },
  },
};

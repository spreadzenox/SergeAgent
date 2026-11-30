// Dictionnaire FR — miroir de serge/mc/libelles.py (événements, dates, phrases).
export const EVENTS = {
  cycle: 'Cycle',
  guard: 'Garde-fou',
  created: 'Créé',
  sent: 'Envoyé',
  'email.to_write': 'E-mail à écrire',
  'email.pending': 'E-mail en attente',
  'email.sending': 'E-mail en cours d’envoi',
  'email.sent': 'E-mail envoyé',
  'email.failed': 'E-mail en échec',
  'email.cancelled': 'E-mail annulé',
  'email.recu': 'E-mail reçu',
  'voice.to_write': 'Appel à préparer',
  'voice.pending': 'Appel en attente',
  'voice.sending': 'Appel en cours',
  'voice.sent': 'Appel passé',
  'voice.failed': 'Appel en échec',
  'voice.cancelled': 'Appel annulé',
  'voice.recu': 'Appel terminé',
  'touch.pending': 'Envoi en attente',
  'touch.sending': 'Envoi en cours',
  'touch.sent': 'Envoi parti',
  'touch.failed': 'Envoi en échec',
  'touch.cancelled': 'Envoi annulé',
  'contact.created': 'Contact ajouté',
  'contact.address_added': 'Adresse ajoutée à un contact',
  'contact.opted_out': 'Contact désinscrit',
  'contact.unblocked_for_test': 'Contact d’essai débloqué',
  'contact.inbound': 'Contact qui a répondu',
  'contact.outbound': 'Contact redevenu silencieux',
  'contacts.cleared': 'Contacts vidés',
  'voice.purged': 'Enregistrements d’appels effacés',
  'touch.waiting_owner': 'Envoi en attente d’un humain',
  'waiting_owner': 'Attend un humain',
  'email.waiting_owner': 'E-mail en attente d’un humain',
  'voice.waiting_owner': 'Appel en attente d’un humain',
  'venture.validate_drafts': 'Validation des brouillons changée',
  'discord.admin_added': 'Administrateur Discord ajouté',
  'discord.admin_removed': 'Administrateur Discord retiré',
  'task.done': 'Tâche terminée',
  'task.failed': 'Tâche échouée',
  'task.restarted': 'Chaîne repartie d’une tâche',
  'trial.started': 'Essai total lancé',
  'trial.stopped': 'Essai total arrêté',
  'prospect.added': 'Prospect ajouté à une campagne',
  'prospect.domain_unchecked': 'Domaine d’un prospect non vérifié (résolveur DNS injoignable)',
  'contact.customer': 'Contact devenu client',
  'task.cancelled': 'Tâche annulée',
  'task.resumed': 'Tâche reprise après un arrêt',
  'write.inserted': 'Ligne ajoutée',
  'write.updated': 'Ligne modifiée',
  'write.refused': 'Écriture refusée',
  'write.skipped': 'Doublon écarté',
  'invocation.compare': 'Tables à comparer changées',
  'link.passed': 'Passage à la main',
  'link.auto': 'Passage automatique changé',
  'pipeline.model': 'Modèle d’un niveau changé',
  'pipeline.text': 'Texte « Qui est Serge » changé',
  'feed.toggled': 'Flux RSS coupé ou rallumé',
  'write.deleted': 'Lignes supprimées',
  mc_act: 'Acte owner',
  'transition.approved': 'Approuvé',
  'transition.rejected': 'Rejeté',
};

export const TYPES_TICKET = {
  GUICHET: 'Guichet',
  FYI: 'Pour info',
  REQUESTED: 'Demande d’évolution',
};

export const LIFECYCLE = {
  CANDIDATE: 'Candidat',
  POC_SELECTED: 'Choisi pour un test',
  SMOKE_READY: 'Test léger prêt',
  SMOKE_RUNNING: 'Test léger en cours',
  SMOKE_DONE: 'Test léger retenu',
  PARKED: 'Mis de côté',
  PRODUCT_BUILDING: 'Produit en construction',
  PRODUCT_READY: 'Produit en vente',
  FULL_RUNNING: 'Prospection lourde en cours',
  KILLED: 'Arrêté',
  TEST: 'Business d’essai',
  // Le B2C (décision Q131).
  B2C_CANDIDATE: 'Idée B2C candidate',
  B2C_SELECTED: 'Idée B2C choisie pour un test',
  B2C_STOPPED: 'Idée B2C arrêtée',
};

export const FUNNEL = {
  NEW: 'Nouveau',
  QUALIFIED: 'Qualifié',
  CONTACTING: 'En prise de contact',
  ENGAGED: 'Engagé',
  INTENT: 'Intention d’achat',
  MEETING: 'Rendez-vous',
  CUSTOMER: 'Client',
  REJECTED: 'Écarté',
  UNREACHABLE: 'Injoignable',
  OPTED_OUT: 'Désinscrit',
  STOPPED: 'Arrêté',
  BLOCKED: 'Bloqué',
  INVALID: 'Fiche invalide',
};

export const ETATS_CAMPAGNE = {
  DRAFT: 'Brouillon',
  READY: 'Prête',
  RUNNING: 'En cours',
  FINISHED: 'Terminée',
  CANCELLED: 'Annulée',
};

export const ETATS_TICKET = {
  DRAFT: 'Brouillon',
  OPEN: 'Ouvert',
  DISCUSSING: 'En discussion',
  APPROVED: 'Approuvé',
  REJECTED: 'Rejeté',
  EXPIRED: 'Expiré',
  EDITED: 'Édité',
};

export const TYPES_OBJET = {
  venture: 'Venture',
  campagne: 'Campagne',
  prospect: 'Prospect',
  client: 'Client',
  facture: 'Facture',
  abonnement: 'Abonnement',
  llm: 'Invocation',
  compte: 'Compte web',
  plateforme: 'Endroit du web',
  ticket: 'Question pour toi',
  lesson: 'Leçon',
  playbook: 'Recette',
  task: 'Tâche',
  lien: 'Lien',
  touch: 'Prise de contact',
  inbound_event: 'Réponse reçue',
  listen_doc: 'Page lue',
  event: 'Fait enregistré',
  file: 'File',
  sqlite: 'SQLite',
  table: 'Table',
  llm_usage: 'Passage',
  ecoute: 'Pages lues',
  outil: 'Outil',
  etape: 'Étape',
  canal: 'Canal',
}

export function verbe(kind) {
  return EVENTS[kind] || String(kind || '').replace(/\./g, ' · ');
}

function duree(abs) {
  const min = Math.floor(abs / 60000);
  if (min < 1) {
    return '';
  }
  if (min < 60) {
    return `${min} min`;
  }
  const h = Math.floor(min / 60);
  if (h < 24) {
    return `${h} h`;
  }
  return `${Math.floor(min / 1440)} j`;
}

export function rel(ts) {
  const diff = Date.now() - Date.parse(ts);
  if (Number.isNaN(diff)) {
    return '';
  }
  const words = duree(Math.abs(diff));
  if (!words) {
    return 'à l’instant';
  }
  return diff < 0 ? `dans ${words}` : `il y a ${words}`;
}

export function depuis(ts) {
  const diff = Date.now() - Date.parse(ts);
  if (Number.isNaN(diff)) {
    return '';
  }
  const words = duree(Math.abs(diff));
  if (!words) {
    return 'à l’instant';
  }
  return diff < 0 ? `dans ${words}` : `depuis ${words}`;
}

export function demarre(ts) {
  const r = rel(ts);
  if (!r || r === 'à l’instant') {
    return 'démarré à l’instant';
  }
  if (r.startsWith('il y a ')) {
    return `démarré ${r}`;
  }
  return r;
}

const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/;

// Une date de la base (ISO, UTC) ? Les fiches l’écrivent à l’heure d’ici.
export function estDate(texte) {
  return ISO.test(String(texte || ''));
}

// « 21/11/2026 22:04:42 », à l’heure de celui qui lit.
export function dateLocale(ts) {
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) {
    return String(ts || '');
  }
  return date.toLocaleString('fr-FR', {dateStyle: 'short', timeStyle: 'medium'});
}

// « 22:04:42 », à l’heure de celui qui lit.
export function heure(ts) {
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) {
    return '';
  }
  return date.toLocaleTimeString('fr-FR');
}

export function allerObjet(type, id) {
  if (!type || !id) {
    return;
  }
  location.hash = `#/objet/${type}/${encodeURIComponent(id)}`;
}

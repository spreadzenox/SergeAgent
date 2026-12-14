// Routeur de fiches objet : page parent ou tiroir feuille.
import {confirmModal, promptModal, toast} from './components.js';
import {
  TYPES_OBJET,
  allerObjet,
  dateLocale,
  depuis,
  estDate,
  heure,
} from './libelles.js';

const TIROIRS = new Set([
  'task',
  'event',
  'touch',
  'inbound_event',
  'listen_doc',
  'llm_usage',
]);

const ADRESSE = /^https?:\/\/\S+$/;

// La valeur d’un champ : une date de la base s’écrit à l’heure d’ici (la
// date exacte reste au survol), une adresse du web devient un lien qui
// s’ouvre à part.
function valeur(texte) {
  const dd = el('dd');
  const brut = String(texte ?? '');
  if (estDate(brut)) {
    dd.textContent = dateLocale(brut);
    dd.title = brut;
  } else if (ADRESSE.test(brut)) {
    const lien = el('a', '', brut);
    lien.href = brut;
    lien.target = '_blank';
    lien.rel = 'noopener noreferrer';
    dd.append(lien);
  } else {
    dd.textContent = brut;
  }
  return dd;
}

function listeChamps(champs, classe) {
  const dl = el('dl', classe);
  for (const champ of champs) {
    dl.append(el('dt', '', champ.k), valeur(champ.v));
  }
  return dl;
}

// Un journal : un fait par ligne, à l’heure d’ici, ses précisions dessous.
function texteJournal(journal) {
  const lignes = [];
  for (const fait of journal) {
    lignes.push(`${heure(fait.ts)}  ${fait.texte}`);
    for (const sous of fait.sous || []) {
      lignes.push(`          ${sous}`);
    }
  }
  return lignes.join('\n');
}

function renderCadre(cadre, apres) {
  const bloc = el('div', 'cadre-fiche');
  bloc.append(el('h3', '', cadre.titre || ''));
  if (cadre.texte) {
    bloc.append(el('p', 'texte-cadre', cadre.texte));
  }
  if ((cadre.champs || []).length) {
    bloc.append(listeChamps(cadre.champs));
  }
  // Une liste rendue par un modèle : un bloc par élément.
  for (const groupe of cadre.groupes || []) {
    bloc.append(listeChamps(groupe, 'groupe-fiche'));
  }
  if ((cadre.journal || []).length) {
    bloc.append(el('pre', 'preuve journal', texteJournal(cadre.journal)));
  }
  if ((cadre.liens || []).length) {
    const ul = el('ul', 'liste-materiel');
    for (const lien of cadre.liens) {
      const li = el('li');
      const btn = el('button', 'clic-ligne', lien.titre);
      btn.type = 'button';
      btn.addEventListener('click', () => allerObjet(lien.type, lien.id));
      li.append(btn);
      ul.append(li);
    }
    bloc.append(ul);
  }
  if (cadre.pre) {
    bloc.append(el('pre', 'preuve', cadre.pre));
  }
  if ((cadre.images || []).length) {
    // Des captures gardées (lot 10) : un clic ouvre l’image en grand.
    const galerie = el('div', 'galerie-fiche');
    for (const image of cadre.images) {
      const lien = el('a');
      lien.href = image.src;
      lien.target = '_blank';
      lien.rel = 'noopener';
      const img = el('img');
      img.src = image.src;
      img.alt = image.legende || '';
      img.loading = 'lazy';
      lien.append(img);
      const figure = el('figure');
      figure.append(lien, el('figcaption', '', image.legende || ''));
      galerie.append(figure);
    }
    bloc.append(galerie);
  }
  if ((cadre.fichiers || []).length) {
    // Des fichiers téléchargés par une page pendant la tâche.
    const ul = el('ul', 'liste-materiel');
    for (const fichier of cadre.fichiers) {
      const lien = el('a', '', fichier.nom);
      lien.href = fichier.src;
      lien.download = fichier.nom;
      const li = el('li');
      li.append(lien);
      ul.append(li);
    }
    bloc.append(ul);
  }
  if (cadre.todo) {
    const note = el('p', 'todo-mc', cadre.todo);
    bloc.append(note);
  }
  if ((cadre.actions || []).length) {
    bloc.append(renderActions(cadre.actions, apres));
  }
  return bloc;
}

function cellule(colonne, texte) {
  if ((colonne === 'Depuis' || colonne === 'Pause') && texte && texte !== '—') {
    return depuis(texte) || texte;
  }
  return estDate(texte) ? dateLocale(texte) : texte;
}

function tableau(data) {
  const wrap = el('div', 'table-scroll');
  const table = el('table', 'matrice');
  const tete = el('tr');
  for (const titre of data.colonnes || []) {
    tete.append(el('th', '', titre));
  }
  const head = el('thead');
  head.append(tete);
  table.append(head);
  const corps = el('tbody');
  for (const ligne of data.lignes || []) {
    const tr = el('tr');
    tr.tabIndex = 0;
    const etat = (ligne.cellules || [])[2] || '';
    if (etat === 'Prochain') {
      tr.className = 'rang-prochain';
    }
    (ligne.cellules || []).forEach((texte, i) => {
      const nom = (data.colonnes || [])[i] || '';
      tr.append(el('td', '', cellule(nom, texte)));
    });
    if (ligne.type && ligne.id) {
      const open = () => allerObjet(ligne.type, ligne.id);
      tr.setAttribute('role', 'link');
      tr.addEventListener('click', open);
      tr.addEventListener('keydown', (ev) => {
        if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); open(); }
      });
    } else {
      tr.style.cursor = 'default';
    }
    corps.append(tr);
  }
  table.append(corps);
  wrap.append(table);
  return wrap;
}

function el(tag, classe, texte) {
  const node = document.createElement(tag);
  if (classe) {
    node.className = classe;
  }
  if (texte) {
    node.textContent = texte;
  }
  return node;
}

async function agir(action) {
  const charge = {...(action.charge || {})};
  if (action.saisie) {
    // Une action qui demande un texte (la consigne d’une invocation) :
    // il part avec la charge, sous le nom que dit la fiche.
    const saisie = action.saisie;
    const valeurs = await promptModal(document.body, {
      title: action.libelle,
      message: saisie.message || '',
      fields: [
        {
          nom: saisie.nom,
          label: saisie.label || '',
          defaut: saisie.defaut || '',
          requis: true,
          // Un choix dans une liste (la réflexion), sinon un long texte.
          ...(saisie.options ? {options: saisie.options} : {multiligne: true, lignes: 24}),
        },
      ],
      confirm: 'Enregistrer',
    });
    if (!valeurs) {
      return false;
    }
    charge[saisie.nom] = valeurs[saisie.nom];
  }
  if (action.champs && action.champs.length) {
    // Un bouton du pipeline qui attend d’autres champs que le business
    // (la consigne d’un point) : sa question les demande, et ils partent
    // dans son formulaire, sous leur libellé.
    const valeurs = await promptModal(document.body, {
      title: `${action.libelle} ?`,
      message: action.confirmer || '',
      fields: action.champs.map((label) => ({
        nom: label,
        label,
        multiligne: true,
        lignes: 4,
      })),
      confirm: action.libelle,
    });
    if (!valeurs) {
      return false;
    }
    charge.form = {...(charge.form || {}), ...valeurs};
  } else if (action.confirmer) {
    const ok = await confirmModal(document.body, {
      title: `${action.libelle} ?`,
      message: action.confirmer,
      confirm: action.libelle,
    });
    if (!ok) {
      return false;
    }
  }
  const res = await fetch(action.route, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(charge),
  });
  const data = await res.json().catch(() => ({}));
  toast(
    document.body,
    res.ok ? `${action.libelle} : fait.` : data.erreur || 'Action refusée.',
    res.ok ? 'succes' : 'erreur',
  );
  return res.ok;
}

// « Envoyer à Serge » (décision Q138) : une consigne et des fichiers. Chaque
// fichier part seul, brut (100 Mo au plus), puis la consigne les nomme.
async function envoyerConsigne(action) {
  const valeurs = await promptModal(document.body, {
    title: action.libelle,
    message:
      'La tâche qui travaille sur ce business la reçoit tout de suite, et les'
      + ' suivantes la liront. Les fichiers (100 Mo au plus chacun) sont copiés'
      + ' dans son chantier, dans /work/fichiers-des-humains/.',
    fields: [
      {nom: 'texte', label: 'Ta consigne', multiligne: true, lignes: 8},
      {nom: 'fichiers', label: 'Fichiers à joindre', fichiers: true},
    ],
    confirm: 'Envoyer',
  });
  if (!valeurs) {
    return false;
  }
  if (!valeurs.texte.trim() && !valeurs.fichiers.length) {
    toast(document.body, 'Écris une consigne ou joins un fichier.', 'erreur');
    return false;
  }
  const venture = action.charge.venture_id;
  const noms = [];
  for (const fichier of valeurs.fichiers) {
    const adresse = `${action.route_fichier}?venture_id=${encodeURIComponent(venture)}`
      + `&nom=${encodeURIComponent(fichier.name)}`;
    const res = await fetch(adresse, {
      method: 'POST',
      headers: {'Content-Type': 'application/octet-stream'},
      body: fichier,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      toast(document.body, `${fichier.name} : ${data.erreur || 'refusé.'}`, 'erreur');
      return false;
    }
    noms.push(data.nom);
  }
  const res = await fetch(action.route, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({venture_id: venture, texte: valeurs.texte, fichiers: noms}),
  });
  const data = await res.json().catch(() => ({}));
  toast(
    document.body,
    res.ok ? 'Consigne envoyée à Serge.' : data.erreur || 'Consigne refusée.',
    res.ok ? 'succes' : 'erreur',
  );
  return res.ok;
}

function renderActions(actions, apres) {
  const barre = el('div', 'barre-policy');
  for (const action of actions) {
    const btn = el('button', 'btn-fort', action.libelle);
    btn.type = 'button';
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        const fait = action.consigne ? await envoyerConsigne(action) : await agir(action);
        if (fait && apres) {
          apres();
        }
      } catch {
        toast(document.body, 'Action injoignable.', 'erreur');
      } finally {
        btn.disabled = false;
      }
    });
    barre.append(btn);
  }
  return barre;
}

export function renderFiche(data, apres = null) {
  const wrap = el('div', 'fiche-objet');
  const badge = el('p', 'badge-type', TYPES_OBJET[data.type] || data.type || '');
  wrap.append(badge);
  if (data.pourquoi) {
    wrap.append(el('p', 'pourquoi', data.pourquoi));
  }
  if ((data.actions || []).length) {
    wrap.append(renderActions(data.actions, apres));
  }
  if ((data.champs || []).length) {
    wrap.append(listeChamps(data.champs));
  }
  for (const cadre of data.cadres || []) {
    wrap.append(renderCadre(cadre, apres));
  }
  if (data.tableau && (data.tableau.colonnes || []).length) {
    const bloc = el('div', 'cadre-fiche');
    if (data.tableau.titre) {
      bloc.append(el('h3', '', data.tableau.titre));
    }
    bloc.append(tableau(data.tableau));
    wrap.append(bloc);
  } else if ((data.enfants || []).length) {
    wrap.append(el('h3', '', 'Suite de l’arbre'));
    const ul = el('ul');
    for (const enfant of data.enfants) {
      const li = el('li');
      const btn = el('button', 'clic-ligne', enfant.titre);
      btn.type = 'button';
      btn.addEventListener('click', () => allerObjet(enfant.type, enfant.id));
      li.append(btn);
      ul.append(li);
    }
    wrap.append(ul);
  }
  if (data.preuve) {
    const details = el('details');
    details.append(el('summary', '', 'Preuve — jusqu’au dernier caractère'));
    details.append(el('pre', 'preuve', data.preuve));
    wrap.append(details);
  }
  const exportBtn = el('button', 'btn-export', 'Exporter le JSON');
  exportBtn.type = 'button';
  exportBtn.addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(data, null, 2)], {
      type: 'application/json',
    });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${data.type || 'objet'}-${data.id || 'fiche'}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  });
  wrap.append(exportBtn);
  return wrap;
}

export async function chargerObjet(type, id) {
  try {
  const res = await fetch(
    `/owner/api/objet?type=${encodeURIComponent(type)}&id=${encodeURIComponent(id)}`,
    {cache: 'no-store'},
  );
  if (!res.ok) {
    return null;
  }
  return res.json();
  } catch {
    toast(document.body, 'Fiche injoignable. Réessaie.', 'erreur');
    return null;
  }
}

export async function monterObjet(main, type, id, active = () => true) {
  main.replaceChildren();
  const data = await chargerObjet(type, id);
  if (!active()) return () => {};
  const fil = el('p', 'fil-ariane');
  const back = el('a', '', '← En direct');
  back.href = '#/live';
  const typeFr = TYPES_OBJET[type] || type;
  const nom = (data && data.titre) || id;
  fil.append(back, document.createTextNode(` · ${typeFr} · ${nom}`));
  main.append(fil);
  if (!data) {
    main.append(el('p', '', 'Objet introuvable — il n’est plus dans le canon.'));
    return () => {};
  }
  main.append(el('h2', '', data.titre || id));
  const refresh = () => { if (active()) monterObjet(main, type, id, active); };
  if (type === 'ticket') {
    const {renderCarte} = await import('./pages/tickets_actes.js');
    if (!active()) return () => {};
    try {
      const res = await fetch(`/owner/api/ticket/carte?ticket=${encodeURIComponent(id)}`);
      const carte = res.ok ? await res.json() : null;
      if (!active()) return () => {};
      if (carte) {
        const panel = el('section', 'panneau'); panel.dataset.carte = 'panneau';
        const heading = el('h3'); heading.dataset.carte = 'titre';
        const body = el('div'); body.dataset.carte = 'corps'; panel.append(heading, body); main.append(panel);
        renderCarte(main, null, carte);
      }
    } catch {
      if (active()) toast(document.body, 'Ticket injoignable.', 'erreur');
    }
  }
  if (type === 'lesson' && data.statement) {
    const text = el('p', 'texte-cadre', data.statement); main.append(text);
    for (const [action, label] of [['modifier', 'Modifier la leçon'], ['supprimer', 'Jeter la leçon']]) {
      const btn = el('button', action === 'supprimer' ? 'danger' : '', label);
      btn.type = 'button';
      btn.addEventListener('click', async () => {
        if (btn.disabled) return;
        btn.disabled = true;
        try {
          let statement = '';
          if (action === 'modifier') {
            const values = await promptModal(document.body, {title: label, message: 'Nouvel énoncé', fields: [{nom: 'statement', label: 'Leçon', defaut: data.statement, requis: true}]});
            if (!values) return;
            statement = values.statement;
          } else if (!await confirmModal(document.body, {title: label, message: data.statement, danger: true})) return;
          const res = await fetch('/owner/api/memory/lesson', {method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({lesson_id: id, action, statement})});
          const result = await res.json();
          toast(document.body, res.ok ? 'Leçon mise à jour.' : result.erreur, res.ok ? 'succes' : 'erreur');
          if (res.ok) action === 'supprimer' ? location.hash = '#/memory' : refresh();
        } catch { toast(document.body, 'Action injoignable.', 'erreur'); }
        finally { btn.disabled = false; }
      });
      main.append(btn);
    }
  }
  main.append(renderFiche(data, refresh));
  return () => {};
}

export function estTiroir(type) {
  return TIROIRS.has(type);
}

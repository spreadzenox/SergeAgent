// Home : récit + graphe + urgents cliquables + activité humaine.
import {
  createGauge,
  fillList,
  li,
  openDrawer,
  toast,
  updateGauge,
} from '../components.js';
import {monterGraphe} from '../graphe.js';
import {brancherCoupes, renderCoupes} from './live_coupes.js';
import {
  densite24h,
  dessineWaveform,
  etatSysteme,
  startNoyau,
  tweenNumber,
} from '../hud.js';
import {
  LIFECYCLE,
  TYPES_TICKET,
  allerObjet,
  depuis,
  heure,
  rel,
  verbe,
} from '../libelles.js';
import {chargerObjet, renderFiche} from '../objets.js';
import {patchSection} from '../patch.js';

function renderHero(main, payload, sig, store) {
  patchSection(main, 'hero', sig, payload);
  const running = payload.running;
  const headline = main.querySelector('#live-headline');
  const coupes = store.get('coupes');
  if (coupes && coupes.payload && coupes.payload.serge === false) {
    headline.textContent =
      'Serge est arrêté : rien ne tourne tant que tu ne le démarres pas.';
    return;
  }
  if (running) {
    headline.textContent =
      `En cours : ${verbe(running.kind)}`
      + ` (${nomVenture(running)})`
      + (running.since ? ` — ${depuis(running.since)}.` : '.');
  } else if (payload.ready > 0) {
    headline.textContent = `${payload.ready} prêts, en attente de traitement.`;
  } else {
    headline.textContent = 'Rien en cours — système calme.';
  }
  const prochain = main.querySelector('.file-hero [data-file="prochain"]');
  if (prochain) {
    // Pas de prochaine tâche : la raison, s'il y en a une (un plafond atteint).
    const texte = payload.next
      ? `Prochain : ${verbe(payload.next.kind)}`
      : payload.attente || '';
    prochain.hidden = !texte;
    prochain.textContent = texte;
  }
}

function canalFr(canal) {
  if (canal === 'email') {
    return 'e-mail';
  }
  if (canal === 'voice') {
    return 'voix';
  }
  return canal || 'canal';
}

function etatCampagne(etat) {
  const noms = {
    DRAFT: 'brouillon',
    READY: 'prête',
    RUNNING: 'en cours',
    FINISHED: 'terminée',
    CANCELLED: 'annulée',
  };
  return noms[etat] || etat || '';
}

function ligneMetriques(u1, u2, u3, points, parEuro, paid) {
  const t = u1 || 0;
  const r = u2 || 0;
  const touch = t <= 1 ? `${t} touchée` : `${t} touchées`;
  const rep = r <= 1 ? `${r} réponse` : `${r} réponses`;
  const pts = Number(points || 0).toLocaleString('fr-FR');
  const rendement = parEuro === null || parEuro === undefined
    ? ''
    : ` · ${Number(parEuro).toLocaleString('fr-FR')} points par euro`;
  return `${touch} · ${rep} · ${u3 || 0} oui · ${pts} points${rendement} · ${paid || 0} € encaissés`;
}

function renderBusiness(main, payload, sig) {
  const sec = main.querySelector('[data-section="business"]');
  if (!sec) {
    return;
  }
  const voix = main.querySelector('#voix-noyau');
  if (voix) {
    voix.textContent = payload.voix || 'Je scrute.';
  }
  const slot = main.querySelector('[data-biz="bandeau"]');
  if (slot) {
    slot.replaceChildren();
    if (payload.venture) {
      const cadre = document.createElement('div');
      cadre.className = 'cadre-venture';
      const etiq = document.createElement('p');
      etiq.className = 'etiq-venture';
      etiq.textContent = 'Venture en cours';
      const titre = document.createElement('button');
      titre.type = 'button';
      titre.className = 'titre-venture';
      titre.textContent = payload.venture.nom;
      titre.addEventListener('click', () =>
        allerObjet('venture', payload.venture.id),
      );
      const cycle = document.createElement('p');
      cycle.className = 'cycle-venture';
      cycle.textContent = LIFECYCLE[payload.venture.lifecycle] || '';
      const met = document.createElement('p');
      met.className = 'met-venture';
      met.textContent = ligneMetriques(
        payload.u1,
        payload.u2,
        payload.u3,
        payload.points,
        payload.points_par_euro,
        payload.paid_eur,
      );
      cadre.append(etiq, titre, cycle, met);
      if ((payload.tests || []).length) {
        const rang = document.createElement('div');
        rang.className = 'tests-venture';
        const sous = document.createElement('p');
        sous.className = 'etiq-tests';
        sous.textContent = 'Campagnes de cette venture';
        rang.append(sous);
        payload.tests.forEach((t) => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'puce-test';
          const n = t.u1 || 0;
          const touch = n <= 1 ? `${n} touchée` : `${n} touchées`;
          b.textContent =
            `Test ${canalFr(t.canal)} · ${etatCampagne(t.etat)} · ${touch}`;
          b.addEventListener('click', () => allerObjet('campagne', t.id));
          rang.append(b);
        });
        cadre.append(rang);
      }
      slot.append(cadre);
    }
  }
  sec.dataset.sig = sig;
}

function renderUrgents(main, payload, sig) {
  const list = main.querySelector('[data-section="urgents"] [data-list]');
  fillList(list, payload.items, 'Aucun urgent. Tout est calme.', (item) => {
    const type = TYPES_TICKET[item.type] || item.type;
    const when = item.expiry_at ? ` — ${rel(item.expiry_at)}` : '';
    const node = li('', item.id);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'lien-urgent';
    btn.textContent = `${item.titre} (${type}${when})`;
    btn.addEventListener('click', () => allerObjet('ticket', item.id));
    node.append(btn);
    return node;
  });
  main.querySelector('[data-section="urgents"]').dataset.sig = sig;
}

// Le business d'une tâche et son pipeline : « Calculatrice · B2C ».
function nomVenture(tache) {
  if (tache.quoi) {
    return tache.quoi;
  }
  return tache.venture_id || 'sans venture';
}

function renderFile(main, payload, sig, store) {
  patchSection(main, 'file', sig, payload);
  const list = main.querySelector('[data-section="file"] [data-list]');
  fillList(list, payload.running, 'File vide.', (item) => {
    const node = li('', item.id);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'clic-ligne';
    btn.textContent = `${verbe(item.kind)} (${nomVenture(item)})`;
    btn.addEventListener('click', () => allerObjet('task', item.id));
    node.append(btn);
    return node;
  });
  const next = main.querySelector('#file-next');
  const texte = payload.next
    ? `Prochain : ${verbe(payload.next.kind)}`
    : payload.attente || '';
  next.hidden = !texte;
  next.textContent = texte;
  // Les tâches échouées qui attendent « Relancer » ou « Laisser » (Q142).
  const echouees = main.querySelector('#file-echouees');
  echouees.hidden = !payload.echecs;
  echouees.textContent = `Échouées à relancer : ${payload.echecs || 0}`;
}

async function ouvrirFeuille(type, id) {
  const data = await chargerObjet(type, id);
  if (!data) {
    toast(document.body, 'Détail introuvable.', 'erreur');
    return;
  }
  openDrawer(document.body, data.titre || id, renderFiche(data));
}

function renderFeed(main, payload, sig) {
  const list = main.querySelector('[data-section="feed"] [data-list]');
  fillList(list, payload.items, 'Aucune activité pour le moment.', (item) => {
    const node = li('');
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'clic-ligne';
    const extra = item.extra || {};
    let cible = null;
    if (extra.ticket_id) {
      cible = ['ticket', extra.ticket_id];
    } else if (extra.touch_id) {
      cible = ['touch', extra.touch_id];
    } else if (extra.task && /^(task\.|mc_act$)/.test(String(item.kind || ''))) {
      // Une tâche finie, ou le bouton qui l’a lancée : sa fiche, où se
      // lit ce qu’elle a rendu.
      cible = ['task', extra.task];
    } else if (extra.event_id) {
      cible = ['event', extra.event_id];
    } else if (extra.contact_id) {
      cible = ['prospect', extra.contact_id];
    }
    // Des tâches pareilles qui se suivent : une ligne, leur nombre.
    const suite = item.n > 1
      ? ` · ${item.n} fois depuis ${heure(item.depuis).slice(0, 5)}`
      : '';
    btn.textContent = `${rel(item.ts)} · ${item.libelle || verbe(item.kind)}${item.titre ? ` — ${item.titre}` : ''}${suite}`;
    if (cible) {
      btn.addEventListener('click', () => allerObjet(cible[0], cible[1]));
    } else {
      btn.addEventListener('click', () => ouvrirFeuille('event', extra.event_id || item.ts));
    }
    node.append(btn);
    return node;
  });
  main.querySelector('[data-section="feed"]').dataset.sig = sig;
  const wave = main.querySelector('[data-hud="wave"]');
  if (wave) {
    dessineWaveform(wave, densite24h(payload.items || [], Date.now()));
  }
}

function tweenNombre(node, cible, format) {
  const prev = parseFloat(node.dataset.v || '0');
  node.dataset.v = String(cible);
  if (prev === cible) {
    node.textContent = format(cible);
    return;
  }
  tweenNumber(node, prev, cible, {format, duration: 400});
}

function lignePensee(fil, libelle, texte, type, id) {
  const dt = document.createElement('dt');
  dt.textContent = libelle;
  const dd = document.createElement('dd');
  if (type && id && texte) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'clic-ligne';
    btn.textContent = texte;
    btn.addEventListener('click', () => allerObjet(type, id));
    dd.append(btn);
  } else {
    dd.textContent = texte || '—';
  }
  fil.append(dt, dd);
}

function renderPensee(main, io) {
  const box = main.querySelector('[data-pensee]');
  if (!box) {
    return;
  }
  const titre = box.querySelector('[data-pensee="titre"]');
  const fil = box.querySelector('[data-pensee="fil"]');
  const tw = box.querySelector('[data-typewriter]');
  const cle = io ? `${io.point || ''}|${io.tache_id || ''}` : '';
  if (box.dataset.cle !== cle) {
    box.dataset.cle = cle;
    if (tw) {
      tw.textContent = '';
    }
  }
  fil.replaceChildren();
  if (!io) {
    titre.textContent = 'Pensée';
    fil.append(document.createTextNode('Personne ne réfléchit pour l’instant.'));
    return;
  }
  titre.textContent = io.sortie ? 'Dernière réflexion' : 'En train d’écrire';
  lignePensee(fil, 'Invocation', io.jugement, 'llm', io.point);
  lignePensee(fil, 'Pipeline', io.pipeline);
  lignePensee(fil, 'Étape', io.etape_titre, 'etape', io.etape);
  lignePensee(fil, 'Tâche', io.tache, 'task', io.tache_id);
  lignePensee(fil, 'Venture', io.venture, 'venture', io.venture_id);
  if (tw && !io.sortie && io.prompt && !tw.textContent) {
    tw.textContent = io.prompt;
  }
}

function renderJauges(main, payload, sig, gauges) {
  const llm = payload.llm || {};
  updateGauge(gauges.llm.node, llm.ratio || 0, llm.ratio > 0.8 ? 'alerte' : '');
  const format = (n) => Number(n || 0).toLocaleString('fr-FR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  // Le coût réel donné par OpenRouter ; les appels dont il n'est pas connu
  // sont signalés à part, jamais estimés.
  const sansCout = Number(llm.jetons_sans_cout || 0) > 0
    ? `, ${llm.jetons_sans_cout} jetons sans coût connu non comptés`
    : '';
  tweenNombre(
    gauges.llm.label,
    llm.tokens_jour || 0,
    (v) => `${llm.libelle || 'Invocations'} : ${Math.round(v)} jetons (${format(llm.eur)} € / ${llm.plafond_eur || 0} €${sansCout})`,
  );
  const mois = payload.mois || {};
  updateGauge(gauges.mois.node, mois.ratio || 0, mois.ratio > 0.8 ? 'alerte' : '');
  gauges.mois.label.textContent =
    `${mois.libelle || 'Ce mois'} : ${format(mois.eur)} € / ${mois.plafond_eur || 0} €`;
  for (const nom of ['email', 'voix']) {
    const barre = payload[nom] || {};
    const slot = gauges[nom];
    if (!slot) {
      continue;
    }
    const lib = barre.libelle || nom;
    if (barre.branche === false) {
      updateGauge(slot.node, 0, '');
      slot.label.textContent = `${lib} : pas branché sur ce serveur`;
      continue;
    }
    updateGauge(slot.node, barre.ratio || 0, barre.ratio > 0.8 ? 'alerte' : '');
    tweenNombre(
      slot.label,
      barre.faits || barre.envoyes || 0,
      (v) => `${lib} : ${Math.round(v)} / ${barre.quota || 0}`,
    );
  }
  main.querySelector('[data-section="jauges"]').dataset.sig = sig;
}

function etatDepuisStore(store) {
  const hero = store.get('hero');
  const urgents = store.get('urgents');
  const feed = store.get('feed');
  const items = feed && feed.payload ? feed.payload.items || [] : [];
  const urgentsItems =
    urgents && urgents.payload ? urgents.payload.items || [] : [];
  return {
    urgents: urgentsItems.length,
    running: hero && hero.payload ? hero.payload.running : null,
    echecRecent: items.length > 0 && items[0].kind === 'task.failed',
  };
}

export function mount(main, store) {
  const tpl = document.getElementById('page-live');
  main.replaceChildren(tpl.content.cloneNode(true));
  const gauges = {};
  for (const name of ['llm', 'mois', 'email', 'voix']) {
    const slot = main.querySelector(`[data-gauge="${name}"]`);
    const label = document.createElement('p');
    const node = createGauge();
    slot.replaceChildren(label, node);
    gauges[name] = {label, node};
  }
  const fileClick = (ev) => {
    const cible = ev.target.closest('[data-file]');
    if (!cible || !main.contains(cible)) {
      return;
    }
    if (cible.dataset.file === 'ouvrir') {
      allerObjet('file', 'canon');
      return;
    }
    if (cible.dataset.file === 'finies' || cible.dataset.file === 'echouees') {
      allerObjet('file', cible.dataset.file);
      return;
    }
    if (cible.dataset.file === 'prochain') {
      const hero = store.get('hero');
      const file = store.get('file');
      const nxt =
        (hero && hero.payload && hero.payload.next)
        || (file && file.payload && file.payload.next);
      if (nxt) {
        allerObjet('task', nxt.id);
      }
    }
  };
  main.addEventListener('click', fileClick);
  const noyau = startNoyau(main.querySelector('[data-hud="noyau"]'), () =>
    etatDepuisStore(store),
  );
  const stoppers = [];
  stoppers.push(brancherCoupes(main, store));
  stoppers.push(() => main.removeEventListener('click', fileClick));
  const rafGraphe = monterGraphe(
    main,
    () => {
      const g = store.get('graphe');
      const b = store.get('business');
      const base = g && g.payload ? g.payload : {};
      return {
        ...base,
        running: b && b.payload ? b.payload.running : null,
      };
    },
    stoppers,
  );
  const renderers = {
    hero: (payload, sg) => renderHero(main, payload, sg, store),
    business: (payload, sg) => renderBusiness(main, payload, sg),
    graphe: (payload, sg) => {
      const sec = main.querySelector('[data-section="graphe"]');
      if (sec) {
        sec.dataset.sig = sg;
      }
      renderPensee(main, payload.io);
      rafGraphe();
    },
    coupes: (payload, sg) => {
      renderCoupes(main, payload, sg);
      const hero = store.get('hero');
      if (hero) {
        renderHero(main, hero.payload, hero.sig, store);
      }
    },
    urgents: (payload, sg) => renderUrgents(main, payload, sg),
    file: (payload, sg) => renderFile(main, payload, sg, store),
    feed: (payload, sg) => renderFeed(main, payload, sg),
    jauges: (payload, sg) => renderJauges(main, payload, sg, gauges),
  };
  const majEtat = () => {
    const tete = main.querySelector('.recit') || main.querySelector('.hero');
    if (tete) {
      tete.dataset.etat = etatSysteme(etatDepuisStore(store));
    }
  };
  const unsubs = Object.keys(renderers).map((section) =>
    store.subscribe(section, (payload, sg) => {
      renderers[section](payload, sg);
      majEtat();
    }),
  );
  for (const [section, env] of store.all()) {
    if (renderers[section]) {
      renderers[section](env.payload, env.sig);
    }
  }
  majEtat();
  return () => {
    unsubs.forEach((unsub) => unsub());
    noyau.stop();
    stoppers.forEach((fn) => fn());
  };
}

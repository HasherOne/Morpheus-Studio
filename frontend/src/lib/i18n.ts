import { useStudio } from '../store/useStudio'

export type Lang = 'it' | 'en' | 'fr'
export const LANGS: { id: Lang; label: string }[] = [
  { id: 'it', label: 'IT' },
  { id: 'en', label: 'EN' },
  { id: 'fr', label: 'FR' },
]

// Italian source strings are the keys; missing entries fall back to Italian.
const EN: Record<string, string> = {
  // Header / Transport / Dock
  Progetto: 'Project',
  'Nome progetto': 'Project name',
  Progetti: 'Projects',
  'Nuovo progetto': 'New project',
  Eliminare: 'Delete',
  Elimina: 'Delete',
  "Torna all'inizio": 'Back to start',
  'Play / Pausa (Spazio)': 'Play / Pause (Space)',
  'Nodi neurali': 'Neural nodes',
  'Nessuna GPU NVIDIA rilevata': 'No NVIDIA GPU detected',
  'Nodo neurale': 'Neural node',
  'dormiente · VRAM libera': 'idle · VRAM free',
  'Telemetria live connessa': 'Live telemetry connected',
  'Riconnessione…': 'Reconnecting…',
  // Lyrics editor
  barre: 'bars',
  barra: 'bar',
  sillabe: 'syllables',
  'Target sottostile:': 'Substyle target:',
  'scrivo…': 'writing…',
  'AI Lyricist non disponibile': 'AI Lyricist unavailable',
  'Sezione vuota: usa Rigenera': 'Empty section: use Regenerate',
  'ha già': 'already has',
  'Tiene le': 'Keeps the',
  'barre scritte e aggiunge le': 'written bars and adds the',
  'mancanti (stessa storia, rime AABB)': 'missing ones (same story, AABB rhymes)',
  Completa: 'Complete',
  Riscrivi: 'Rewrite',
  "con l'AI Lyricist": 'with the AI Lyricist',
  Rigenera: 'Regenerate',
  'Scrivi le tue barre qui… usa (yeah) o *skrt* per gli ad-libs': 'Write your bars here… use (yeah) or *skrt* for ad-libs',
  'Rime interne': 'Internal rhymes',
  'Suggerimento di flow': 'Flow suggestion',
  'Backend non raggiungibile': 'Backend unreachable',
  'Ollama offline': 'Ollama offline',
  'Modello LLM locale': 'Local LLM model',
  Scarica: 'Download',
  'Tema / concept (es. riscatto dalla periferia, notte a Milano…)': 'Theme / concept (e.g. rising from the suburbs, night in the city…)',
  'Creatività (temperature)': 'Creativity (temperature)',
  Crea: 'Creat.',
  Tutte: 'All',
  'Toglie gli ad-libs e marca il respiro: virgola sulle rime sospese, punto a chiusura':
    'Removes ad-libs and marks the breath: comma on suspended rhymes, period at closure',
  'Pulisci per Voce': 'Clean for Voice',
  "Dizione Fonetica AI: prima di ACE-Step/YuE2 il modello Ollama selezionato segna gli accenti (si-nò-nimo) sul testo inviato al motore. L'editor resta invariato.":
    'AI Phonetic Diction: before ACE-Step/YuE2 the selected Ollama model marks accents (si-nò-nimo) on the text sent to the engine. The editor stays unchanged.',
  "Scrivi tutte le sezioni con l'AI Lyricist": 'Write all sections with the AI Lyricist',
  Scrivi: 'Write',
  'Genera testo': 'Generate lyrics',
  Genera: 'Generate',
  '= sillabe/barra (giallo = fuori target)': '= syllables/bar (yellow = off target)',
  '= schema rime finali': '= end-rhyme scheme',
  '= rime interne': '= internal rhymes',
  '= ad-libs': '= ad-libs',
  // Production panel
  Generazione: 'Generation',
  'Download modello': 'Model download',
  Output: 'Output',
  'Solo Beat': 'Beat Only',
  'Beat + Voce': 'Beat + Vocals',
  'Motore audio': 'Audio engine',
  'Non supporta': 'Does not support',
  'da installare': 'to install',
  Esecuzione: 'Execution',
  'Locale (GPU)': 'Local (GPU)',
  'Cloud (RunPod)': 'Cloud (RunPod)',
  'Nascondi API key': 'Hide API key',
  'Mostra API key': 'Show API key',
  'Generazione su GPU cloud a piena precisione (YuE-7B / MiniMax Music 3 BF16). La separazione Demucs resta in locale.':
    'Full-precision cloud GPU generation (YuE-7B / MiniMax Music 3 BF16). Demucs separation stays local.',
  "Voce dal testo dell'AI Lyricist:": "Vocals from the AI Lyricist's lyrics:",
  'barre inviate automaticamente al motore.': 'bars sent automatically to the engine.',
  'Nessun testo: scrivi o genera le barre nella scheda AI Lyricist prima di generare la voce.':
    'No lyrics: write or generate bars in the AI Lyricist tab before generating vocals.',
  'Separazione stem': 'Stem separation',
  'Controllo Qualità Voce': 'Vocal Quality Gate',
  'Whisper riascolta ogni blocco e ritenta una volta solo se la voce va in loop':
    'Whisper re-listens to each block and retries once only if the vocals loop',
  'Aderenza al testo': 'Lyric adherence',
  'Più alto = segue il testo invece di improvvisare (più lento)':
    'Higher = follows the lyrics instead of improvising (slower)',
  'YuE2: più alto = il modello segue il testo invece di improvvisare (generazione più lenta)':
    'YuE2: higher = model follows the lyrics instead of improvising (slower generation)',
  'Creatività voce': 'Vocal creativity',
  'Più basso = più fedele al testo, più alto = più libero':
    'Lower = more faithful to the lyrics, higher = freer',
  'YuE2: più basso = più fedele al testo, più alto = più libero':
    'YuE2: lower = more faithful to the lyrics, higher = freer',
  'Piano melodico': 'Melodic plan',
  'Take': 'Takes',
  'N take su seed diversi · Whisper sceglie il migliore': 'N takes on different seeds · Whisper picks the best',
  'Best-of-N: genera N take e tiene quella con più parole riconosciute': 'Best-of-N: generates N takes and keeps the one with the most words recognized',
  'YuE2: cosa pianifica il modello prima di cantare (melody può stabilizzare il groove)':
    'YuE2: what the model plans before singing (melody may stabilize the groove)',
  'Solo melodia': 'Melody only',
  'Spento': 'Off',
  'vuoto = casuale': 'empty = random',
  'Usa ultimo': 'Use last',
  "Usa il seed dell'ultimo render": "Use the last render's seed",
  'Svuota: torna al seed casuale': 'Clear: back to random seed',
  'GENERAZIONE…': 'GENERATING…',
  'GENERA BEAT': 'GENERATE BEAT',
  'GENERA TRACCIA': 'GENERATE TRACK',
  Diagnostica: 'Diagnostics',
  errore: 'error',
  'Importa audio': 'Import audio',
  'Aggiungi traccia (WAV/MP3/FLAC)': 'Add track (WAV/MP3/FLAC)',
  // Timeline
  'Rimuovi traccia': 'Remove track',
  'Timeline multitraccia': 'Multitrack timeline',
  tracce: 'tracks',
  'decodifica audio…': 'decoding audio…',
  Adatta: 'Fit',
  'Nessuna traccia.': 'No tracks.',
  'Scegli uno stile e premi': 'Pick a style and press',
  ', oppure importa un file audio.': ', or import an audio file.',
  Sezioni: 'Sections',
  // Style panel
  'Struttura brano': 'Song structure',
  Battute: 'Bars',
  Su: 'Up',
  'Giù': 'Down',
  Rimuovi: 'Remove',
  'Stile & Sottogenere': 'Style & Subgenre',
  Sottostili: 'Substyles',
  'Tonalità (Key)': 'Key',
  'Prompt sonoro': 'Sound prompt',
  // Nodes panel
  'Stima VRAM rispetto a 16 GB': 'VRAM estimate vs 16 GB',
  Attivazioni: 'Activations',
  'Attiva un nodo che alloca': 'Fire a node that allocates',
  'GB in VRAM, esegue GEMM sui Tensor Core e rilascia tutto con empty_cache + gc.collect.':
    'GB in VRAM, runs GEMM on Tensor Cores and releases everything with empty_cache + gc.collect.',
  'Event log neurale': 'Neural event log',
  'Nessun evento ancora.': 'No events yet.',
  // Mixer
  'Doppio click: 0 dB': 'Double click: 0 dB',
  'Pan (trascina / doppio click = centro)': 'Pan (drag / double click = center)',
  'Il mixer si popola quando generi o importi tracce.': 'The mixer fills up when you generate or import tracks.',
  'Il mixdown applica volume, pan, mute e solo correnti + master limiter.':
    'The mixdown applies current volume, pan, mute and solo + master limiter.',
}

const FR: Record<string, string> = {
  // Header / Transport / Dock
  Progetto: 'Projet',
  'Nome progetto': 'Nom du projet',
  Progetti: 'Projets',
  'Nuovo progetto': 'Nouveau projet',
  Eliminare: 'Supprimer',
  Elimina: 'Supprimer',
  "Torna all'inizio": 'Retour au début',
  'Play / Pausa (Spazio)': 'Lecture / Pause (Espace)',
  'Nodi neurali': 'Nœuds neuronaux',
  'Nessuna GPU NVIDIA rilevata': 'Aucun GPU NVIDIA détecté',
  'Nodo neurale': 'Nœud neuronal',
  'dormiente · VRAM libera': 'inactif · VRAM libre',
  'Telemetria live connessa': 'Télémétrie connectée',
  'Riconnessione…': 'Reconnexion…',
  // Lyrics editor
  barre: 'mesures',
  barra: 'mesure',
  sillabe: 'syllabes',
  'Target sottostile:': 'Cible du sous-style :',
  'scrivo…': 'écriture…',
  'AI Lyricist non disponibile': 'AI Lyricist indisponible',
  'Sezione vuota: usa Rigenera': 'Section vide : utilisez Régénérer',
  'ha già': 'a déjà',
  'Tiene le': 'Garde les',
  'barre scritte e aggiunge le': 'mesures écrites et ajoute les',
  'mancanti (stessa storia, rime AABB)': 'manquantes (même histoire, rimes AABB)',
  Completa: 'Compléter',
  Riscrivi: 'Réécrire',
  "con l'AI Lyricist": "avec l'AI Lyricist",
  Rigenera: 'Régénérer',
  'Scrivi le tue barre qui… usa (yeah) o *skrt* per gli ad-libs': 'Écris tes mesures ici… utilise (yeah) ou *skrt* pour les ad-libs',
  'Rime interne': 'Rimes internes',
  'Suggerimento di flow': 'Suggestion de flow',
  'Backend non raggiungibile': 'Backend inaccessible',
  'Ollama offline': 'Ollama hors ligne',
  'Modello LLM locale': 'Modèle LLM local',
  Scarica: 'Télécharger',
  'Tema / concept (es. riscatto dalla periferia, notte a Milano…)': 'Thème / concept (ex. rédemption de la banlieue, nuit en ville…)',
  'Creatività (temperature)': 'Créativité (température)',
  Crea: 'Créa',
  Tutte: 'Toutes',
  'Toglie gli ad-libs e marca il respiro: virgola sulle rime sospese, punto a chiusura':
    'Supprime les ad-libs et marque la respiration : virgule sur les rimes suspendues, point à la clôture',
  'Pulisci per Voce': 'Nettoyer pour la voix',
  "Dizione Fonetica AI: prima di ACE-Step/YuE2 il modello Ollama selezionato segna gli accenti (si-nò-nimo) sul testo inviato al motore. L'editor resta invariato.":
    "Diction phonétique IA : avant ACE-Step/YuE2, le modèle Ollama sélectionné marque les accents sur le texte envoyé au moteur. L'éditeur reste inchangé.",
  "Scrivi tutte le sezioni con l'AI Lyricist": "Écrire toutes les sections avec l'AI Lyricist",
  Scrivi: 'Écrire',
  'Genera testo': 'Générer les paroles',
  Genera: 'Générer',
  '= sillabe/barra (giallo = fuori target)': '= syllabes/mesure (jaune = hors cible)',
  '= schema rime finali': '= schéma de rimes finales',
  '= rime interne': '= rimes internes',
  '= ad-libs': '= ad-libs',
  // Production panel
  Generazione: 'Génération',
  'Download modello': 'Téléchargement du modèle',
  Output: 'Sortie',
  'Solo Beat': 'Beat seul',
  'Beat + Voce': 'Beat + Voix',
  'Motore audio': 'Moteur audio',
  'Non supporta': 'Ne supporte pas',
  'da installare': 'à installer',
  Esecuzione: 'Exécution',
  'Locale (GPU)': 'Local (GPU)',
  'Cloud (RunPod)': 'Cloud (RunPod)',
  'Nascondi API key': 'Masquer la clé API',
  'Mostra API key': 'Afficher la clé API',
  'Generazione su GPU cloud a piena precisione (YuE-7B / MiniMax Music 3 BF16). La separazione Demucs resta in locale.':
    'Génération sur GPU cloud en pleine précision (YuE-7B / MiniMax Music 3 BF16). La séparation Demucs reste en local.',
  "Voce dal testo dell'AI Lyricist:": "Voix depuis les paroles de l'AI Lyricist :",
  'barre inviate automaticamente al motore.': 'mesures envoyées automatiquement au moteur.',
  'Nessun testo: scrivi o genera le barre nella scheda AI Lyricist prima di generare la voce.':
    "Pas de paroles : écris ou génère les mesures dans l'onglet AI Lyricist avant de générer la voix.",
  'Separazione stem': 'Séparation des stems',
  'Controllo Qualità Voce': 'Contrôle qualité de la voix',
  'Whisper riascolta ogni blocco e ritenta una volta solo se la voce va in loop':
    'Whisper réécoute chaque bloc et réessaie une seule fois si la voix boucle',
  'Aderenza al testo': 'Adhérence aux paroles',
  'Più alto = segue il testo invece di improvvisare (più lento)':
    'Plus haut = suit les paroles au lieu d\'improviser (plus lent)',
  'YuE2: più alto = il modello segue il testo invece di improvvisare (generazione più lenta)':
    'YuE2 : plus haut = le modèle suit les paroles au lieu d\'improviser (génération plus lente)',
  'Creatività voce': 'Créativité vocale',
  'Più basso = più fedele al testo, più alto = più libero':
    'Plus bas = plus fidèle aux paroles, plus haut = plus libre',
  'YuE2: più basso = più fedele al testo, più alto = più libero':
    'YuE2 : plus bas = plus fidèle aux paroles, plus haut = plus libre',
  'Piano melodico': 'Plan mélodique',
  'Take': 'Prises',
  'N take su seed diversi · Whisper sceglie il migliore': 'N prises sur seeds différents · Whisper choisit la meilleure',
  'Best-of-N: genera N take e tiene quella con più parole riconosciute': 'Best-of-N : génère N prises et garde celle avec le plus de mots reconnus',
  'YuE2: cosa pianifica il modello prima di cantare (melody può stabilizzare il groove)':
    'YuE2 : ce que le modèle planifie avant de chanter (melody peut stabiliser le groove)',
  'Solo melodia': 'Mélodie seule',
  'Spento': 'Désactivé',
  'vuoto = casuale': 'vide = aléatoire',
  'Usa ultimo': 'Dernier',
  "Usa il seed dell'ultimo render": 'Utiliser le seed du dernier rendu',
  'Svuota: torna al seed casuale': 'Effacer : retour au seed aléatoire',
  'GENERAZIONE…': 'GÉNÉRATION…',
  'GENERA BEAT': 'GÉNÉRER BEAT',
  'GENERA TRACCIA': 'GÉNÉRER PISTE',
  Diagnostica: 'Diagnostic',
  errore: 'erreur',
  'Importa audio': 'Importer audio',
  'Aggiungi traccia (WAV/MP3/FLAC)': 'Ajouter piste (WAV/MP3/FLAC)',
  // Timeline
  'Rimuovi traccia': 'Supprimer la piste',
  'Timeline multitraccia': 'Timeline multipiste',
  tracce: 'pistes',
  'decodifica audio…': 'décodage audio…',
  Adatta: 'Ajuster',
  'Nessuna traccia.': 'Aucune piste.',
  'Scegli uno stile e premi': 'Choisis un style et appuie sur',
  ', oppure importa un file audio.': ', ou importe un fichier audio.',
  Sezioni: 'Sections',
  // Style panel
  'Struttura brano': 'Structure du morceau',
  Battute: 'Mesures',
  Su: 'Monter',
  'Giù': 'Descendre',
  Rimuovi: 'Supprimer',
  'Stile & Sottogenere': 'Style & Sous-genre',
  Sottostili: 'Sous-styles',
  'Tonalità (Key)': 'Tonalité (Key)',
  'Prompt sonoro': 'Prompt sonore',
  // Nodes panel
  'Stima VRAM rispetto a 16 GB': 'Estimation VRAM vs 16 Go',
  Attivazioni: 'Activations',
  'Attiva un nodo che alloca': 'Active un nœud qui alloue',
  'GB in VRAM, esegue GEMM sui Tensor Core e rilascia tutto con empty_cache + gc.collect.':
    'Go en VRAM, exécute un GEMM sur les Tensor Cores et libère tout avec empty_cache + gc.collect.',
  'Event log neurale': "Journal d'événements neuronal",
  'Nessun evento ancora.': 'Aucun événement pour le moment.',
  // Mixer
  'Doppio click: 0 dB': 'Double clic : 0 dB',
  'Pan (trascina / doppio click = centro)': 'Pan (glisser / double clic = centre)',
  'Il mixer si popola quando generi o importi tracce.': 'Le mixeur se remplit quand tu génères ou importes des pistes.',
  'Il mixdown applica volume, pan, mute e solo correnti + master limiter.':
    'Le mixdown applique volume, pan, mute et solo actuels + limiteur master.',
}

export const STR: Record<Lang, Record<string, string>> = { it: {}, en: EN, fr: FR }

/** Translate an Italian UI string into the current UI language (fallback: the string itself). */
export function t(s: string): string {
  const l = useStudio.getState().uiLang
  return l === 'it' ? s : (STR[l][s] ?? s)
}

/** Reactive variant for components: re-renders when the UI language changes. */
export function useT(): (s: string) => string {
  const l = useStudio((s) => s.uiLang)
  return (s: string) => (l === 'it' ? s : (STR[l][s] ?? s))
}

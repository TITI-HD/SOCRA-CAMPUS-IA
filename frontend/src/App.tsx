import { useEffect, useState, type FormEvent } from 'react';
import { Activity, BookOpen, Bot, CheckCircle2, CircleUserRound, Cpu, Database, FileUp, Gauge, GraduationCap, HardDrive, History, LogOut, MessageCircle, MonitorPlay, Plus, RefreshCw, Send, ShieldCheck, Sparkles, Users, Video } from 'lucide-react';
import { api, ApiError, json, type Course, type User } from './api';

type Tab = 'documents' | 'lessons' | 'tutor' | 'chat' | 'quizzes' | 'flashcards' | 'live' | 'admin' | 'ai';

export default function App() {
  const [token, setToken] = useState<string | null>('cookie-session');
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [courses, setCourses] = useState<Course[]>([]);
  const [selected, setSelected] = useState<Course | null>(null);
  const [tab, setTab] = useState<Tab>('documents');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [detail, setDetail] = useState<any>(null);
  const [status, setStatus] = useState<any>(null);

  const canTeach = user?.role === 'admin' || user?.role === 'teacher';
  const openmaicBrowserUrl = `${window.location.protocol}//${window.location.hostname}:3000`;
  const flash = (message: string) => { setNotice(message); window.setTimeout(() => setNotice(''), 5000); };
  const run = async <T,>(work: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true); setError('');
    try { return await work(); } catch (e) { setError(e instanceof Error ? e.message : 'Une erreur est survenue.'); return undefined; }
    finally { setBusy(false); }
  };

  async function refreshCourses() {
    if (!token) return;
    const items = await api<Course[]>('/courses', {}, token);
    setCourses(items);
    if (selected) {
      const updated = items.find(c => c.id === selected.id);
      if (updated) setSelected(updated);
    }
  }

  async function selectCourse(course: Course) {
    setSelected(course); setTab('documents');
    await run(async () => {
      const data = await api<any>(`/courses/${course.id}`, {}, token);
      setDetail(data);
      const integration = await api<any>('/integrations/status', {}, token);
      setStatus(integration);
    });
  }

 useEffect(() => {
  if (!token) { setAuthChecked(true); return; }
  setAuthChecked(false);

  let cancelled = false;

  async function loadDashboard() {
    // 1. Vérifier l'authentification
    try {
      const me = await api<User>('/auth/me', {}, token);

      if (cancelled) return;
      setUser(me);
      setAuthChecked(true);
    } catch (e) {
      if (cancelled) return;

      // Déconnexion uniquement si le serveur refuse réellement le token
      if (e instanceof ApiError && e.status === 401) {
        setToken(null);
        setUser(null);
        setAuthChecked(true);
      } else {
        setError(e instanceof Error ? e.message : 'Erreur de vérification du compte.');
        setAuthChecked(true);
      }
      return;
    }

    // 2. Charger les cours sans supprimer la session en cas d'erreur
    try {
      const items = await api<Course[]>('/courses', {}, token);

      if (cancelled) return;
      setCourses(items);

      // 3. Charger le premier cours si disponible
      if (items.length > 0) {
        const first = items[0];
        setSelected(first);

        try {
          const d = await api<any>(`/courses/${first.id}`, {}, token);
          if (!cancelled) setDetail(d);
        } catch (e) {
          if (!cancelled) {
            setError(e instanceof Error ? e.message : 'Erreur de chargement du cours.');
          }
        }

        // 4. Charger les intégrations indépendamment
        try {
          const integration = await api<any>('/integrations/status', {}, token);
          if (!cancelled) setStatus(integration);
        } catch (e) {
          if (!cancelled) {
            setError(e instanceof Error ? e.message : 'Erreur de chargement des intégrations.');
          }
        }
      }
    } catch (e) {
      if (!cancelled) {
        setError(e instanceof Error ? e.message : 'Erreur de chargement des cours.');
      }
    }
  }

  loadDashboard();

  return () => {
    cancelled = true;
  };
}, [token]);

  function logout() { void api('/auth/logout', { method: 'POST' }); setToken(null); setUser(null); setCourses([]); setSelected(null); setDetail(null); }

  if (!authChecked) return <div className="auth-loading">Vérification de la session…</div>;
  if (!token || !user) return <AuthScreen onAuthenticated={() => { setToken('cookie-session'); }} />;

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><GraduationCap size={23}/></div><div><strong>SOCRA</strong><span>Campus local</span></div></div>
      <div className="side-label">ESPACE DE FORMATION</div>
      <div className="course-list-head"><span>Mes cours</span><button className="icon-button" title="Actualiser" onClick={() => run(refreshCourses)}><RefreshCw size={15}/></button></div>
      <div className="course-list">
        {courses.map(course => <button key={course.id} className={`course-link ${selected?.id === course.id ? 'active' : ''}`} onClick={() => selectCourse(course)}><BookOpen size={16}/><span>{course.title}</span></button>)}
        {!courses.length && <p className="muted small">Aucun cours disponible. Demande à un responsable d'en créer un.</p>}
      </div>
      <button className={`course-link assistant-link ${tab === 'chat' && !selected ? 'active' : ''}`} onClick={() => { setSelected(null); setDetail(null); setTab('chat'); }}><MessageCircle size={16}/><span>Assistant IA</span></button>
      {canTeach && <button className={`course-link admin-link ${tab === 'ai' ? 'active' : ''}`} onClick={() => { setSelected(null); setDetail(null); setTab('ai'); }}><Activity size={16}/><span>Capacités IA</span></button>}
      {user.role === 'admin' && <button className={`course-link admin-link ${tab === 'admin' ? 'active' : ''}`} onClick={() => { setSelected(null); setDetail(null); setTab('admin'); }}><ShieldCheck size={16}/><span>Administration</span></button>}
      {canTeach && <CreateCourse token={token} onCreated={async () => { await refreshCourses(); flash('Cours créé.'); }}/>} 
      <div className="sidebar-bottom"><div className="user-card"><div className="avatar"><CircleUserRound size={18}/></div><div className="user-meta"><strong>{user.full_name}</strong><span>{roleLabel(user.role)}</span></div></div><button className="logout" onClick={logout}><LogOut size={16}/> Déconnexion</button></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div><div className="eyebrow">PLATEFORME PÉDAGOGIQUE LOCALE</div><h1>{selected?.title || (tab === 'admin' ? 'Administration SOCRA' : tab === 'ai' ? 'Diagnostic des capacités IA' : tab === 'chat' ? 'Assistant IA' : 'Bienvenue sur SOCRA')}</h1><p>{selected ? `${selected.subject} · version ${selected.version}` : (tab === 'admin' ? 'Gestion des comptes, des rôles et des accès' : tab === 'ai' ? 'Mesure des ressources locales et des performances des modèles' : tab === 'chat' ? 'Conversations générales et recherche dans plusieurs documents' : 'Apprentissage, accompagnement et évaluation')}</p></div><div className="topbar-right"><div className={`status-pill ${status?.ollama_available ? 'online' : 'offline'}`}><span className="dot"/>{status?.ollama_available ? 'Modèles IA prêts' : 'Modèles IA à installer'}</div>{status?.openmaic_available&&<a className="openmaic-link" href={openmaicBrowserUrl} target="_blank" rel="noreferrer"><MonitorPlay size={14}/> Ouvrir OpenMAIC</a>}<div className="secure-label"><ShieldCheck size={15}/> Données sur le réseau local</div></div></header>
      {error && <div className="alert error">{error}<button onClick={() => setError('')}>×</button></div>}
      {notice && <div className="alert success">{notice}</div>}
      {selected ? <>
        <section className="welcome-strip"><div className="welcome-icon"><Sparkles size={20}/></div><div><strong>Bonjour {user.full_name.split(' ')[0]} !</strong><span>Travaille à partir des documents du cours. SOCRA t'aide à comprendre en te guidant par questions.</span></div><span className="source-note">Réponses ancrées dans les PDF du cours</span></section>
        <nav className="tabs">
          <TabButton active={tab==='documents'} onClick={()=>setTab('documents')} icon={<FileUp size={16}/>} label="Documents"/>
          <TabButton active={tab==='lessons'} onClick={()=>setTab('lessons')} icon={<BookOpen size={16}/>} label="Leçons"/>
          <TabButton active={tab==='tutor'} onClick={()=>setTab('tutor')} icon={<MessageCircle size={16}/>} label="Tuteur SOCRA"/>
          <TabButton active={tab==='chat'} onClick={()=>setTab('chat')} icon={<Bot size={16}/>} label="Assistant multi-documents"/>
          <TabButton active={tab==='quizzes'} onClick={()=>setTab('quizzes')} icon={<CheckCircle2 size={16}/>} label="Quiz & scores"/>
          <TabButton active={tab==='flashcards'} onClick={()=>setTab('flashcards')} icon={<BookOpen size={16}/>} label="Cartes mémoire"/>
          <TabButton active={tab==='live'} onClick={()=>setTab('live')} icon={<Video size={16}/>} label="Classe virtuelle"/>
        </nav>
        <div className="content-grid">
          <div className="primary-panel">
            {tab==='documents' && <DocumentsPanel course={selected} detail={detail} token={token} canTeach={!!canTeach} busy={busy} onRefresh={async()=>{ const d=await api<any>(`/courses/${selected.id}`,{},token);setDetail(d); await refreshCourses(); }} run={run} flash={flash}/>}
            {tab==='lessons' && <LessonsPanel course={selected} detail={detail} token={token} canTeach={!!canTeach} run={run} refresh={async()=>{const d=await api<any>(`/courses/${selected.id}`,{},token);setDetail(d);}} flash={flash}/>}
            {tab==='tutor' && <TutorPanel course={selected} token={token} run={run}/>}
            {tab==='chat' && <StudyChatPanel key={selected.id} token={token} courses={courses} initialCourseId={selected.id}/>}
            {tab==='quizzes' && <QuizPanel course={selected} token={token} canTeach={!!canTeach} run={run} flash={flash}/>}
            {tab==='flashcards' && <FlashcardsPanel course={selected} token={token} canTeach={!!canTeach} run={run} flash={flash}/>}
            {tab==='live' && <MeetingsPanel course={selected} token={token} user={user} canTeach={!!canTeach} run={run} flash={flash}/>}
          </div>
          <aside className="right-panel"><h3>Vue d'ensemble</h3><div className="stat-card"><span>Documents importés</span><strong>{detail?.documents?.length ?? '—'}</strong><small>PDF du cours</small></div><div className="stat-card"><span>Leçons disponibles</span><strong>{detail?.lessons?.length ?? '—'}</strong><small>Brouillons et publiées</small></div><div className="stat-card"><span>Version du cours</span><strong>{selected.version}</strong><small>Modifications tracées</small></div><div className="integration-card"><div className="integration-title"><Bot size={17}/> Services locaux</div><ServiceLine label="PostgreSQL + pgvector" ok={!!status?.pgvector_available}/><ServiceLine label="Ollama / modèle IA" ok={!!status?.ollama_available}/><ServiceLine label="OCR PDF scannés" ok={!!status?.ocr_available}/><ServiceLine label="BBB (URL + secret)" ok={!!status?.bigbluebutton_configured}/><ServiceLine label="OpenMAIC" ok={!!status?.openmaic_available}/><small>Un service non configuré reste désactivé, sans simuler son fonctionnement.</small></div>{canTeach&&(user.role==='admin'||detail?.created_by===user.id)&&<CourseTeamPanel course={selected} token={token} run={run} flash={flash}/>}</aside>
        </div>
      </> : tab === 'chat' ? <div className="primary-panel admin-page"><StudyChatPanel key="global-chat" token={token} courses={courses} initialCourseId={null}/></div> : tab === 'ai' && canTeach ? <div className="primary-panel admin-page"><AIDiagnosticsPanel token={token}/></div> : tab === 'admin' && user.role === 'admin' ? <div className="primary-panel admin-page"><AdminPanel token={token} run={run} flash={flash}/></div> : <div className="empty-state"><GraduationCap size={40}/><h2>Aucun cours attribué</h2><p>Un enseignant ou un administrateur doit créer un cours et te donner accès.</p></div>}
      <footer>SOCRA · Environnement local · Les contenus générés par IA doivent être relus et validés par un responsable.</footer>
    </main>
    {busy && <div className="busy-indicator"><span className="spinner"/> Traitement en cours…</div>}
  </div>;
}

type StudyChatSession = { id: string; title: string; course_id: string | null; document_ids: string[] | null; updated_at: string };
type StudyChatSource = { chunk_id: string; document_id: string; filename: string; page_number: number; citation: string; score: number };
type StudyChatMessage = { id: string; role: 'user' | 'assistant'; content: string; sources: StudyChatSource[]; created_at?: string };
type ChatDocument = { id: string; filename: string; status: string; chunk_count: number };

function StudyChatPanel({token,courses,initialCourseId}:{token:string;courses:Course[];initialCourseId:string|null}) {
 const [courseId,setCourseId]=useState(initialCourseId||'');
 const [documents,setDocuments]=useState<ChatDocument[]>([]);
 const [selectedDocumentIds,setSelectedDocumentIds]=useState<string[]>([]);
 const [sessions,setSessions]=useState<StudyChatSession[]>([]);
 const [sessionId,setSessionId]=useState('');
 const [messages,setMessages]=useState<StudyChatMessage[]>([]);
 const [draft,setDraft]=useState('');
 const [loading,setLoading]=useState(false);
 const [error,setError]=useState('');
 const [notice,setNotice]=useState('');

 useEffect(()=>{setCourseId(initialCourseId||'');},[initialCourseId]);
 useEffect(()=>{
  let active=true;
  async function load(){
   setLoading(true);setError('');setSessionId('');setMessages([]);setSelectedDocumentIds([]);
   try{
    const query=courseId?`?course_id=${encodeURIComponent(courseId)}`:'';
    const [items,detail]=await Promise.all([
      api<StudyChatSession[]>(`/chat/sessions${query}`,{},token),
      courseId?api<any>(`/courses/${courseId}`,{},token):Promise.resolve(null),
    ]);
    if(!active)return;
    setSessions(items);
    setDocuments((detail?.documents||[]) as ChatDocument[]);
    if(items.length){setSessionId(items[0].id);setSelectedDocumentIds(items[0].document_ids||[]);}
   }catch(e){if(active)setError(e instanceof Error?e.message:'Impossible de charger les conversations.');}
   finally{if(active)setLoading(false);}
  }
  void load();return()=>{active=false;};
 },[courseId,token]);

 useEffect(()=>{
  if(!sessionId){setMessages([]);return;}
  let active=true;
  api<StudyChatMessage[]>(`/chat/sessions/${sessionId}/messages`,{},token)
    .then(items=>{if(active)setMessages(items);})
    .catch(e=>{if(active)setError(e instanceof Error?e.message:'Impossible de charger les messages.');});
  return()=>{active=false;};
 },[sessionId,token]);

 async function reloadSessions(preferId?:string){
  const query=courseId?`?course_id=${encodeURIComponent(courseId)}`:'';
  const items=await api<StudyChatSession[]>(`/chat/sessions${query}`,{},token);
  setSessions(items);
  const target=preferId||items[0]?.id||'';
  setSessionId(target);
  const targetSession=items.find(item=>item.id===target);
  setSelectedDocumentIds(targetSession?.document_ids||[]);
 }
 async function createSession(){
  setLoading(true);setError('');
  try{
   const result=await api<StudyChatSession>('/chat/sessions',{method:'POST',body:JSON.stringify({title:'Nouvelle conversation',course_id:courseId||null,document_ids:courseId&&selectedDocumentIds.length?selectedDocumentIds:null})},token);
   await reloadSessions(result.id);setMessages([]);setNotice('Nouvelle conversation créée.');
  }catch(e){setError(e instanceof Error?e.message:'Création de conversation impossible.');}
  finally{setLoading(false);}
 }
 async function sendMessage(event:FormEvent){
  event.preventDefault();const content=draft.trim();if(!content||!sessionId||loading)return;
  setLoading(true);setError('');
  try{
   const result=await api<{user_message:StudyChatMessage;assistant_message:StudyChatMessage}>(`/chat/sessions/${sessionId}/messages`,{method:'POST',body:JSON.stringify({content})},token);
   setMessages(current=>[...current,result.user_message,result.assistant_message]);setDraft('');
   await reloadSessions(sessionId);
  }catch(e){setError(e instanceof Error?e.message:'Le message n’a pas pu être envoyé.');}
  finally{setLoading(false);}
 }
 function chooseSession(item:StudyChatSession){setSessionId(item.id);setSelectedDocumentIds(item.document_ids||[]);}
 function toggleDocument(id:string,checked:boolean){setSelectedDocumentIds(current=>checked?[...current,id]:current.filter(value=>value!==id));}

 return <section className="study-chat-panel">
  <PanelHeading icon={<Bot/>} title="Assistant IA et conversations documentaires" subtitle="Un assistant de discussion classique, ou une conversation appuyée sur plusieurs PDF d’un même cours. Le tuteur socratique reste séparé."/>
  {error&&<div className="alert error">{error}<button onClick={()=>setError('')}>×</button></div>}
  {notice&&<div className="alert success">{notice}</div>}
  <div className="study-chat-layout">
   <aside className="study-chat-sidebar">
    <label className="chat-field-label">Contexte de la conversation<select value={courseId} onChange={e=>setCourseId(e.target.value)}><option value="">Conversation générale (sans documents)</option>{courses.map(course=><option key={course.id} value={course.id}>{course.title}</option>)}</select></label>
    {courseId&&<div className="chat-doc-picker"><strong>Documents consultés</strong><p>{selectedDocumentIds.length?'La recherche se limite aux documents cochés.':'Tous les documents indexés du cours seront consultés.'} Cette sélection sera appliquée à la prochaine conversation.</p>{documents.filter(doc=>doc.chunk_count>0).map(doc=><label key={doc.id}><input type="checkbox" checked={selectedDocumentIds.includes(doc.id)} onChange={e=>toggleDocument(doc.id,e.target.checked)}/><span>{doc.filename}<small>{doc.chunk_count} segments · {doc.status}</small></span></label>)}{!documents.some(doc=>doc.chunk_count>0)&&<small className="muted">Aucun document indexé pour le moment.</small>}</div>}
    <button className="primary-button full" onClick={createSession} disabled={loading}><Plus size={14}/> Nouvelle conversation</button>
    <div className="chat-session-heading">Historique</div>
    <div className="chat-session-list">{sessions.map(item=><button key={item.id} className={sessionId===item.id?'active':''} onClick={()=>chooseSession(item)}><MessageCircle size={14}/><span>{item.title||'Conversation sans titre'}</span></button>)}{!sessions.length&&<small className="muted">Aucune conversation enregistrée.</small>}</div>
   </aside>
   <div className="study-chat-main">
    <div className="study-chat-messages">{messages.map(message=><article key={message.id} className={`study-chat-message ${message.role}`}><div className="study-chat-role">{message.role==='user'?'Vous':'SOCRA · Assistant'}</div><p>{message.content}</p>{message.sources?.length>0&&<div className="study-chat-sources"><strong>Sources utilisées</strong>{message.sources.map(source=><span key={source.chunk_id}>{source.filename} · page {source.page_number}</span>)}</div>}</article>)}{!messages.length&&<div className="chat-empty"><Bot size={28}/><strong>Parlons de ton apprentissage</strong><p>Pose une question générale ou sélectionne un cours et plusieurs documents pour obtenir une réponse appuyée sur leurs contenus.</p></div>}</div>
    <form className="study-chat-composer" onSubmit={sendMessage}><textarea value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Écris ta question…" rows={3} maxLength={6000} disabled={!sessionId||loading}/><button className="primary-button" disabled={!sessionId||!draft.trim()||loading}><Send size={15}/>{loading?'Traitement…':'Envoyer'}</button></form>
    <small className="chat-privacy-note">Les conversations sont privées au compte connecté. Les réponses documentaires affichent les références des passages récupérés.</small>
   </div>
  </div>
 </section>;
}

function roleLabel(role: string) { return ({admin:'Administrateur',teacher:'Enseignant',student:'Apprenant'} as Record<string,string>)[role] || role; }
function TabButton({active,onClick,icon,label}:{active:boolean;onClick:()=>void;icon:any;label:string}) { return <button onClick={onClick} className={`tab ${active?'active':''}`}>{icon}{label}</button>; }
function ServiceLine({label,ok}:{label:string;ok:boolean}) { return <div className="service-line"><span>{label}</span><span className={`service-state ${ok?'ok':'ko'}`}>{ok?'Prêt':'À configurer'}</span></div>; }

function AuthScreen({onAuthenticated}:{onAuthenticated:()=>void}) {
  const [mode,setMode]=useState<'login'|'register'>('login'); const [email,setEmail]=useState(''); const [password,setPassword]=useState(''); const [name,setName]=useState(''); const [error,setError]=useState(''); const [busy,setBusy]=useState(false);
  async function submit(e:FormEvent) { e.preventDefault(); setBusy(true);setError('');try { if(mode==='register') await api('/auth/register',{method:'POST',body:JSON.stringify({email,full_name:name,password})}); await api<any>('/auth/login',{method:'POST',body:JSON.stringify({email,password})});onAuthenticated(); } catch(err){setError(err instanceof Error?err.message:'Connexion impossible.')}finally{setBusy(false);} }
  return <div className="auth-page"><div className="auth-card"><div className="auth-brand"><div className="brand-mark"><GraduationCap size={26}/></div><div><strong>SOCRA</strong><span>Apprendre en comprenant</span></div></div><div className="auth-illustration"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="auth-book"><BookOpen size={45}/></div><Sparkles className="spark spark-a"/><Bot className="spark spark-b"/></div><h1>{mode==='login'?'Bon retour !':'Créer un compte apprenant'}</h1><p className="auth-sub">Connecte-toi à ton espace de formation local.</p><form onSubmit={submit} className="auth-form">{mode==='register'&&<label>Nom complet<input required minLength={2} value={name} onChange={e=>setName(e.target.value)} placeholder="Ton nom"/></label>}<label>Adresse e-mail<input required type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="nom@exemple.com"/></label><label>Mot de passe<input required minLength={10} type="password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="10 caractères minimum"/></label>{error&&<div className="alert error">{error}</div>}<button className="primary-button full" disabled={busy}>{busy?'Connexion…':mode==='login'?'Se connecter':'Créer mon compte'}</button></form><p className="switch-auth">{mode==='login'?"Pas encore de compte ?":"Déjà inscrit ?"} <button onClick={()=>{setMode(mode==='login'?'register':'login');setError('')}}>{mode==='login'?'Créer un compte':'Se connecter'}</button></p><div className="auth-foot"><ShieldCheck size={14}/> Les comptes apprenants sont créés ici. Les rôles enseignants sont attribués par un administrateur.</div></div></div>;
}

function CreateCourse({token,onCreated}:{token:string;onCreated:()=>void}) { const [open,setOpen]=useState(false);const [title,setTitle]=useState('');const [subject,setSubject]=useState('SIGEC');const [description,setDescription]=useState('');const [error,setError]=useState('');async function submit(e:FormEvent){e.preventDefault();setError('');try{await api('/courses',{method:'POST',body:JSON.stringify({title,subject,description})},token);setTitle('');setDescription('');setOpen(false);onCreated();}catch(err){setError(err instanceof Error?err.message:'Création impossible.')}}return <div className="create-course">{!open?<button className="create-course-button" onClick={()=>setOpen(true)}><Plus size={15}/> Nouveau cours</button>:<form onSubmit={submit} className="create-form"><input required minLength={3} placeholder="Titre du cours" value={title} onChange={e=>setTitle(e.target.value)}/><input placeholder="Matière" value={subject} onChange={e=>setSubject(e.target.value)}/><textarea placeholder="Description" value={description} onChange={e=>setDescription(e.target.value)}/>{error&&<small className="error-text">{error}</small>}<div className="button-row"><button type="button" className="secondary-button" onClick={()=>setOpen(false)}>Annuler</button><button className="primary-button">Créer</button></div></form>}</div>; }

function DocumentsPanel({course,detail,token,canTeach,onRefresh,run,flash}:{course:Course;detail:any;token:string;canTeach:boolean;busy:boolean;onRefresh:()=>Promise<void>;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;flash:(msg:string)=>void}) {
 const [file,setFile]=useState<File|null>(null);
 async function upload(e:FormEvent){e.preventDefault();if(!file)return;await run(async()=>{const form=new FormData();form.append('file',file);const result=await api<any>(`/courses/${course.id}/documents`,{method:'POST',body:form},token);flash(`${result.filename} : ${result.status} (${result.chunk_count} segments)`);setFile(null);await onRefresh();});}
 async function reindex(id:string){await run(async()=>{const result=await api<any>(`/courses/${course.id}/documents/${id}/reindex`,{method:'POST'},token);flash(`Réindexation : ${result.status}`);await onRefresh();});}
 return <section><PanelHeading icon={<FileUp/>} title="Documents sources" subtitle="Ajoute les PDF qui serviront de base aux leçons, quiz et réponses de SOCRA."/>{canTeach&&<form onSubmit={upload} className="upload-box"><div className="upload-icon"><FileUp size={24}/></div><div className="upload-copy"><strong>Importer un document PDF</strong><span>Extraction du texte, OCR des pages scannées si Tesseract est installé, puis indexation locale.</span><input type="file" accept="application/pdf,.pdf" onChange={e=>setFile(e.target.files?.[0]||null)}/></div><button className="primary-button" disabled={!file}>Importer</button></form>}<div className="section-title">Corpus du cours <span>{detail?.documents?.length||0}</span></div>{!detail?.documents?.length?<EmptyMessage text="Aucun document n'a encore été importé."/>:<div className="document-list">{detail.documents.map((doc:any)=><div className="document-row" key={doc.id}><div className="pdf-icon">PDF</div><div className="document-meta"><strong>{doc.filename}</strong><span>{doc.page_count} pages · {doc.chunk_count} segments · version {doc.version}</span></div><div className={`tag ${doc.status==='indexed'?'tag-green':doc.status==='failed'?'tag-red':'tag-amber'}`}>{doc.status==='indexed'?'Indexé':doc.status==='queued'?'En attente':doc.status==='processing'?'En traitement':doc.status==='text_extracted_no_embeddings'?'Texte extrait · embeddings absents':doc.status==='failed'?'Échec du traitement':'À vérifier'}</div>{canTeach&&['failed','text_extracted_no_embeddings'].includes(doc.status)&&<button className="secondary-button" onClick={()=>reindex(doc.id)}>Relancer</button>}</div>)}</div>}<div className="tip-box"><strong>À savoir</strong><p>Un PDF scanné sans couche texte doit être OCRisé avant import. Pour fonctionner entièrement hors ligne, installe d'abord les modèles Ollama et conserve-les dans leur volume Docker.</p></div></section>;
}

function LessonsPanel({course,detail,token,canTeach,run,refresh,flash}:{course:Course;detail:any;token:string;canTeach:boolean;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;refresh:()=>Promise<void>;flash:(msg:string)=>void}) { const [instruction,setInstruction]=useState('Construis une leçon structurée avec objectifs, explications progressives, exemples et récapitulatif. Cite les pages des PDF.');const [lesson,setLesson]=useState<any>(null);async function generate(){const result=await run(()=>api<any>(`/courses/${course.id}/lessons/generate`,{method:'POST',body:JSON.stringify({instruction})},token));if(result){setLesson(result);await refresh();flash('Leçon générée en brouillon. Elle doit être relue avant publication.')}}async function openLesson(id:string){const result=await run(()=>api<any>(`/courses/${course.id}/lessons/${id}`,{},token));if(result)setLesson(result);}async function publish(){if(!lesson)return;const result=await run(()=>api<any>(`/courses/${course.id}/lessons/${lesson.id}/publish`,{method:'POST'},token));if(result){setLesson({...lesson,status:'published'});await refresh();flash('Leçon publiée.')}}return <section><PanelHeading icon={<BookOpen/>} title="Leçons pédagogiques" subtitle="Les leçons générées sont sauvegardées comme brouillons jusqu'à validation humaine."/>{canTeach&&<div className="generator-box"><label>Consigne pédagogique<textarea rows={3} value={instruction} onChange={e=>setInstruction(e.target.value)}/></label><button className="primary-button" onClick={generate}><Sparkles size={16}/> Générer à partir des PDF</button></div>}<div className="lesson-list">{detail?.lessons?.map((item:any)=><button key={item.id} className={`lesson-row ${lesson?.id===item.id?'selected':''}`} onClick={()=>openLesson(item.id)}><div className="lesson-icon"><BookOpen size={18}/></div><div><strong>{item.title}</strong><span>Version {item.version}</span></div><span className={`tag ${item.status==='published'?'tag-green':'tag-amber'}`}>{item.status==='published'?'Publiée':'Brouillon'}</span></button>)}{!detail?.lessons?.length&&<EmptyMessage text="Les leçons apparaîtront ici après génération à partir des documents."/>}</div>{lesson&&<article className="lesson-preview"><div className="lesson-preview-head"><div><div className="eyebrow">APERÇU DE LA LEÇON · V{lesson.version}</div><h2>{lesson.title}</h2></div>{canTeach&&lesson.status!=='published'&&<button className="primary-button" onClick={publish}>Valider et publier</button>}</div>{(lesson.objectives||[]).length>0&&<><h3>Objectifs</h3><ul>{lesson.objectives.map((o:string,i:number)=><li key={i}>{o}</li>)}</ul></>}{(lesson.content?.sections||[]).map((s:any,i:number)=><div className="lesson-section" key={i}><h3>{s.title}</h3><p>{s.body}</p></div>)}{lesson.content?.recap&&<div className="tip-box"><strong>À retenir</strong><p>{lesson.content.recap}</p></div>}<div className="source-note">Sources : {(lesson.sources||[]).map((s:any)=>s.citation).join(' · ')||'Non indiquées'}</div></article>}</section>; }

function TutorPanel({course,token,run}:{course:Course;token:string;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>}) {
 const [text,setText]=useState('');const [session,setSession]=useState<string|undefined>();
 const [messages,setMessages]=useState<{role:string;content:string;sources?:any[]}[]>([{role:'assistant',content:'Bonjour ! Je suis SOCRA. Choisis une notion du cours qui te pose problème. Je vais t’accompagner par petites questions, en m’appuyant sur les documents.'}]);
 const [notes,setNotes]=useState<any[]>([]);const [noteTitle,setNoteTitle]=useState('Mes notes');const [noteContent,setNoteContent]=useState('');const [guide,setGuide]=useState<any>(null);
 async function loadNotes(){const data=await api<any[]>(`/courses/${course.id}/notes`,{},token);setNotes(data);}
 useEffect(()=>{run(loadNotes);/* eslint-disable-next-line react-hooks/exhaustive-deps */},[course.id]);
 async function saveNote(e:FormEvent){e.preventDefault();if(!noteContent.trim())return;const saved=await run(()=>api<any>(`/courses/${course.id}/notes`,{method:'POST',body:JSON.stringify({title:noteTitle,content:noteContent})},token));if(saved){setNoteContent('');await loadNotes();}}
 async function deleteNote(id:string){const r=await run(()=>api<any>(`/courses/${course.id}/notes/${id}`,{method:'DELETE'},token));if(r)await loadNotes();}
 async function generateGuide(){const r=await run(()=>api<any>(`/tutor/study-guide/${course.id}`,{method:'POST'},token));if(r)setGuide(r);}
 async function send(e:FormEvent){e.preventDefault();if(!text.trim())return;const question=text.trim();setText('');setMessages(old=>[...old,{role:'user',content:question}]);const result=await run(()=>api<any>('/tutor/chat',{method:'POST',body:JSON.stringify({course_id:course.id,message:question,session_id:session})},token));if(result){setSession(result.session_id);setMessages(old=>[...old,{role:'assistant',content:result.reply,sources:result.sources}]);}}
 return <section><PanelHeading icon={<Bot/>} title="Tuteur socratique SOCRA" subtitle="Une question à la fois. Le tuteur tient compte des PDF, de tes notes privées et des erreurs déjà repérées."/>
 <div className="notes-workspace"><div className="notes-form"><div className="notes-title"><BookOpen size={16}/> <strong>Mes notes personnelles</strong><span>privées</span></div><form onSubmit={saveNote}><input value={noteTitle} onChange={e=>setNoteTitle(e.target.value)} placeholder="Titre de la note"/><textarea rows={3} value={noteContent} onChange={e=>setNoteContent(e.target.value)} placeholder="Colle ici tes notes, tes résumés ou ce que tu as compris du cours…"/><button className="secondary-button" disabled={!noteContent.trim()}><Plus size={14}/> Enregistrer la note</button></form><div className="saved-notes">{notes.map(n=><div className="saved-note" key={n.id}><span>{n.title}</span><button type="button" title="Supprimer" onClick={()=>deleteNote(n.id)}>×</button></div>)}{!notes.length&&<small>Aucune note enregistrée.</small>}</div><button className="study-guide-button" onClick={generateGuide}><Sparkles size={14}/> Créer ma leçon de révision personnalisée</button></div>
 {guide&&<div className="personal-guide"><div className="guide-header"><strong>{guide.study_guide.title}</strong><button onClick={()=>setGuide(null)}>×</button></div><p className="guide-meta">Générée à partir de {guide.based_on_notes} note(s), des erreurs et des documents indexés.</p>{(guide.study_guide.objectives||[]).map((o:string,i:number)=><p className="guide-objective" key={i}>• {o}</p>)}{(guide.study_guide.sections||[]).map((sec:any,i:number)=><div key={i}><h4>{sec.title}</h4><p>{sec.body}</p></div>)}{guide.study_guide.recap&&<div className="tip-box"><strong>Récapitulatif</strong><p>{guide.study_guide.recap}</p></div>}</div>}
 </div>
 <div className="chat-shell"><div className="chat-banner"><Sparkles size={17}/><span>SOCRA · Tuteur pédagogique local</span><small>Basé sur le corpus du cours</small></div><div className="chat-messages">{messages.map((m,i)=><div className={`message ${m.role}`} key={i}><div className="message-avatar">{m.role==='assistant'?<Bot size={16}/>:<CircleUserRound size={16}/>}</div><div className="message-body"><div className="message-role">{m.role==='assistant'?'SOCRA':'Toi'}</div><p>{m.content}</p>{m.sources&&m.sources.length>0&&<div className="citations">{m.sources.map((s:any,j:number)=><span key={j}>📄 {s.citation}</span>)}</div>}{m.role==='assistant'&&'speechSynthesis' in window&&<button className="speak-button" type="button" onClick={()=>{window.speechSynthesis.cancel();const utterance=new SpeechSynthesisUtterance(m.content);utterance.lang='fr-FR';window.speechSynthesis.speak(utterance)}}>▶ Écouter la réponse</button>}</div></div>)}</div><form className="chat-form" onSubmit={send}><textarea value={text} onChange={e=>setText(e.target.value)} placeholder="Explique-moi ce que tu ne comprends pas…" rows={2}/><button className="send-button" disabled={!text.trim()}><Send size={17}/></button></form><div className="chat-hint">Évite d'envoyer des données confidentielles. Les réponses dépendent des documents indexés et du modèle local.</div></div></section>;
}

function QuizPanel({course,token,canTeach,run,flash}:{course:Course;token:string;canTeach:boolean;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;flash:(msg:string)=>void}) {const [quizzes,setQuizzes]=useState<any[]>([]);const [active,setActive]=useState<any>(null);const [answers,setAnswers]=useState<Record<string,number>>({});const [result,setResult]=useState<any>(null);const [count,setCount]=useState(10);const [difficulty,setDifficulty]=useState('progressive');const [progress,setProgress]=useState<any>(null);const [classProgress,setClassProgress]=useState<any>(null);async function load(){const qs=await api<any[]>(`/courses/${course.id}/quizzes`,{},token);setQuizzes(qs);setProgress(await api<any>(`/courses/${course.id}/progress`,{},token));if(canTeach){setClassProgress(await api<any>(`/courses/${course.id}/progress/class`,{},token));}}useEffect(()=>{run(load);/* eslint-disable-next-line react-hooks/exhaustive-deps */},[course.id]);async function generate(){const r=await run(()=>api<any>(`/courses/${course.id}/quizzes/generate`,{method:'POST',body:JSON.stringify({count,difficulty})},token));if(r){flash(`Quiz créé : ${r.questions_count} questions.`);await load();}}async function openQuiz(id:string){const q=await run(()=>api<any>(`/quizzes/${id}`,{},token));if(q){setActive(q);setAnswers({});setResult(null);}}async function submit(e:FormEvent){e.preventDefault();if(!active)return;const payload={answers:active.questions.map((q:any)=>({question_id:q.id,selected_index:answers[q.id]}))};const r=await run(()=>api<any>(`/quizzes/${active.id}/submit`,{method:'POST',body:JSON.stringify(payload)},token));if(r){setResult(r);await load();}}return <section><PanelHeading icon={<CheckCircle2/>} title="Évaluation adaptative" subtitle="Les questions sont générées à partir des cours. Les erreurs et les réussites orientent les prochains quiz."/>{canTeach&&<div className="class-progress-panel"><div className="class-progress-stats"><div><span>Apprenants évalués</span><strong>{classProgress?.learners_with_attempts??0}</strong></div><div><span>Tentatives</span><strong>{classProgress?.attempts_count??0}</strong></div><div><span>Moyenne de classe</span><strong>{classProgress?.average_score_percent??0}%</strong></div></div><div><strong>Notions à reprendre en classe</strong><p>{classProgress?.weak_topics?.length?classProgress.weak_topics.join(' · '):(classProgress?.insufficient_sample_topics?.length?`Échantillon insuffisant pour conclure : ${classProgress.insufficient_sample_topics.join(' · ')}`:'Aucune notion fragile détectée pour le moment.')}</p></div><small>Les résultats sont agrégés et ne montrent pas les notes nominatives.</small></div>}{canTeach&&<div className="generator-box inline-generator"><label>Nombre de questions<select value={count} onChange={e=>setCount(Number(e.target.value))}><option value={5}>5</option><option value={10}>10</option><option value={15}>15</option><option value={20}>20</option></select></label><label>Difficulté<select value={difficulty} onChange={e=>setDifficulty(e.target.value)}><option value="progressive">Progressive</option><option value="easy">Facile</option><option value="medium">Intermédiaire</option><option value="hard">Avancée</option></select></label><button className="primary-button" onClick={generate}><Sparkles size={15}/> Générer un quiz</button></div>}<div className="progress-strip"><div><span>Points de maîtrise</span><strong>{progress?.mastery_points??0} PM</strong></div><div><span>Quiz réalisés</span><strong>{progress?.attempts?.length??0}</strong></div><div><span>Notions fragiles</span><strong>{progress?.weak_topics?.length??0}</strong></div></div>{(progress?.weak_topics||[]).length>0&&<div className="tip-box"><strong>À retravailler en priorité</strong><p>{progress.weak_topics.join(', ')}</p></div>}<div className="quiz-catalog">{quizzes.map(q=><button className="quiz-card" key={q.id} onClick={()=>openQuiz(q.id)}><div className="quiz-card-icon"><CheckCircle2/></div><div><strong>{q.title}</strong><span>{q.questions_count} questions · seuil {q.threshold}%</span></div><span>Commencer →</span></button>)}{!quizzes.length&&<EmptyMessage text="Aucun quiz. Un responsable peut en générer à partir des PDF."/>}</div>{active&&!result&&<form className="quiz-attempt" onSubmit={submit}><div className="quiz-attempt-head"><div><div className="eyebrow">ÉVALUATION EN COURS</div><h2>{active.title}</h2></div><span>{active.questions.length} questions</span></div>{active.questions.map((q:any,i:number)=><fieldset className="question" key={q.id}><legend>{i+1}. {q.prompt}</legend><div className="choice-list">{q.choices.map((choice:string,index:number)=><label className={`choice ${answers[q.id]===index?'chosen':''}`} key={index}><input type="radio" name={q.id} checked={answers[q.id]===index} onChange={()=>setAnswers(old=>({...old,[q.id]:index}))}/><span>{choice}</span></label>)}</div></fieldset>)}<button className="primary-button" disabled={Object.keys(answers).length!==active.questions.length}>Remettre mes réponses</button></form>}{result&&<div className="result-panel"><div className="result-score"><strong>{result.score}/{result.total}</strong><span>{result.score_percent}%</span><b className={result.passed?'passed':'failed'}>{result.passed?'Réussi':'À retravailler'}</b></div><p>{result.passed?'Bravo !':'Reprends les points ci-dessous et demande à SOCRA de t’aider.'} {result.recovered_topics?.length?`Notions récupérées : ${result.recovered_topics.join(', ')}.`:''}</p>{result.corrections.map((c:any,i:number)=><div className="correction-row" key={c.question_id}><strong>{i+1}. {c.is_correct?'Bonne réponse':'À revoir'} · {c.topic}</strong><p>{c.explanation}</p><small>Référence : {c.source_reference||'Non précisée'}</small></div>)}<button className="secondary-button" onClick={()=>{setResult(null);setActive(null)}}>Fermer le corrigé</button></div>}</section>; }

function FlashcardsPanel({course,token,canTeach,run,flash}:{course:Course;token:string;canTeach:boolean;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;flash:(msg:string)=>void}) {
 const [cards,setCards]=useState<any[]>([]);const [active,setActive]=useState<any>(null);const [showBack,setShowBack]=useState(false);const [count,setCount]=useState(12);
 async function load(){const data=await api<any[]>(`/courses/${course.id}/flashcards/due?limit=30`,{},token);setCards(data);setActive(data[0]||null);setShowBack(false);}
 useEffect(()=>{run(load);/* eslint-disable-next-line react-hooks/exhaustive-deps */},[course.id]);
 async function generate(){const result=await run(()=>api<any>(`/courses/${course.id}/flashcards/generate`,{method:'POST',body:JSON.stringify({count})},token));if(result){flash(`${result.created} cartes mémoire créées.`);await load();}}
 async function review(quality:number){if(!active)return;const result=await run(()=>api<any>(`/flashcards/${active.id}/review`,{method:'POST',body:JSON.stringify({quality})},token));if(result){flash(`Carte révisée · prochain rappel dans ${result.interval_days} jour(s).`);await load();}}
 return <section><PanelHeading icon={<BookOpen/>} title="Cartes mémoire" subtitle="Révise par rappel actif. Les cartes reviennent automatiquement selon tes réponses."/>{canTeach&&<div className="generator-box inline-generator"><label>Nombre de cartes<select value={count} onChange={e=>setCount(Number(e.target.value))}><option value={6}>6</option><option value={12}>12</option><option value={20}>20</option><option value={30}>30</option></select></label><button className="primary-button" onClick={generate}><Sparkles size={15}/> Générer depuis les PDF</button></div>}<div className="flashcard-summary"><strong>{cards.length}</strong><span>cartes à réviser maintenant</span><button className="secondary-button" onClick={()=>run(load)}><RefreshCw size={14}/> Actualiser</button></div>{active?<div className="flashcard-study"><div className="flashcard-topic">{active.topic} · {active.repetitions} répétition(s)</div><div className="flashcard-face"><span>{showBack?'RÉPONSE':'QUESTION'}</span><p>{showBack?active.back:active.front}</p>{showBack&&active.source_reference&&<small>Source : {active.source_reference}</small>}</div>{!showBack?<button className="primary-button" onClick={()=>setShowBack(true)}>Afficher la réponse</button>:<div className="flashcard-ratings"><span>Comment as-tu retrouvé la réponse ?</span><div><button onClick={()=>review(0)}>Pas su</button><button onClick={()=>review(2)}>Difficile</button><button onClick={()=>review(3)}>Correct</button><button onClick={()=>review(4)}>Bien</button><button onClick={()=>review(5)}>Facile</button></div></div>}</div>:<EmptyMessage text={canTeach?'Aucune carte à réviser. Génère des cartes à partir des documents du cours.':'Aucune carte à réviser pour le moment.'}/>}</section>;
}

function formatBytes(value:number|null|undefined):string {
 if(value===null||value===undefined||!Number.isFinite(value)) return 'Non mesuré';
 const units=['o','Ko','Mo','Go','To'];let amount=value;let index=0;
 while(amount>=1024&&index<units.length-1){amount/=1024;index++;}
 return `${amount.toFixed(index===0?0:1)} ${units[index]}`;
}

function AIDiagnosticsPanel({token}:{token:string}) {
 const [report,setReport]=useState<any>(null);const [benchmark,setBenchmark]=useState<any>(null);
 const [loading,setLoading]=useState(true);const [testing,setTesting]=useState(false);const [error,setError]=useState('');
 async function load(){setLoading(true);setError('');try{setReport(await api<any>('/ai/diagnostics',{},token));}catch(e){setError(e instanceof Error?e.message:'Impossible de charger le diagnostic IA.');}finally{setLoading(false);}}
 useEffect(()=>{void load();/* eslint-disable-next-line react-hooks/exhaustive-deps */},[token]);
 async function runBenchmark(){setTesting(true);setError('');try{setBenchmark(await api<any>('/ai/benchmark',{method:'POST',body:JSON.stringify({include_chat:true,include_embeddings:true})},token));await load();}catch(e){setError(e instanceof Error?e.message:'Le benchmark local a échoué.');}finally{setTesting(false);}}
 const engine=report?.engine;const resources=report?.resources;const models=report?.models;
 const chatStatus=engine?.provider_status?.chat;const embeddingStatus=engine?.provider_status?.embeddings;
 const memory=resources?.memory;const disk=resources?.disk;
 return <section className="ai-diagnostics">
  <PanelHeading icon={<Activity/>} title="Diagnostic des capacités IA" subtitle="Évalue les ressources de cette machine et mesure les modèles réellement exécutés en local."/>
  <div className={`ai-engine-banner ${engine?.ready?'ready':'not-ready'}`}><div className="ai-engine-icon"><Bot size={22}/></div><div><strong>{engine?.ready?'Moteur IA local opérationnel':'Moteur IA local non prêt'}</strong><span>{chatStatus?.daemon_available?'Ollama répond sur la machine ou le réseau local.':'Serveur Ollama non détecté à l’adresse configurée.'}</span></div><div className="ai-local-lock"><ShieldCheck size={16}/> 100 % local</div></div>
  {error&&<div className="alert error">{error}</div>}
  <div className="ai-section-heading"><div><h3>Ressources matérielles</h3><p>{resources?.platform||'Lecture des informations système…'}</p></div><button className="secondary-button" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualiser</button></div>
  <div className="ai-resource-grid">
   <div className="ai-resource-card"><div className="ai-card-label"><Cpu size={17}/> Processeur</div><strong>{resources?.cpu?.logical_cores??'—'} cœurs logiques</strong><span>{resources?.cpu?.name||'Nom non détecté'}</span></div>
   <div className="ai-resource-card"><div className="ai-card-label"><Database size={17}/> Mémoire RAM</div><strong>{formatBytes(memory?.available_bytes)} libres</strong><span>{formatBytes(memory?.total_bytes)} au total · source : {memory?.measurement_source||'—'}</span></div>
   <div className="ai-resource-card"><div className="ai-card-label"><HardDrive size={17}/> Stockage</div><strong>{formatBytes(disk?.free_bytes)} libres</strong><span>{formatBytes(disk?.total_bytes)} au total</span></div>
   <div className="ai-resource-card"><div className="ai-card-label"><Gauge size={17}/> Accélération GPU</div><strong>{resources?.gpus?.length?`${resources.gpus.length} GPU détecté(s)`:'Aucun GPU NVIDIA détecté'}</strong><span>{resources?.gpus?.length?resources.gpus.map((gpu:any)=>gpu.name).join(', '):'Détection via nvidia-smi'}</span></div>
  </div>
  <div className="ai-recommendation"><strong>Lecture indicative des ressources : {resources?.recommendation?.profile||'En attente'}</strong><p>{resources?.recommendation?.message||'Le diagnostic matériel est en cours.'}</p></div>
  <div className="ai-section-heading"><div><h3>Modèles locaux</h3><p>Un modèle est déclaré disponible uniquement s’il est réellement présent dans Ollama.</p></div></div>
  <div className="ai-model-list">
   <div className="ai-model-row"><div><strong>Génération · {models?.generation||'—'}</strong><span>Chat, tutorat, leçons, quiz et flashcards</span></div><span className={`tag ${chatStatus?.chat_model_available?'tag-green':'tag-red'}`}>{chatStatus?.chat_model_available?'Installé':'Absent'}</span></div>
   <div className="ai-model-row"><div><strong>Embeddings · {models?.embedding||'—'}</strong><span>Indexation PDF et recherche RAG · {models?.embedding_dimensions??'—'} dimensions</span></div><span className={`tag ${embeddingStatus?.embedding_model_available?'tag-green':'tag-red'}`}>{embeddingStatus?.embedding_model_available?'Installé':'Absent'}</span></div>
  </div>
  {(!chatStatus?.chat_model_available||!embeddingStatus?.embedding_model_available)&&<div className="tip-box ai-install-help"><strong>Installer les modèles sur la machine locale</strong><p>Avec Docker Compose, lance : <code>docker compose --profile models run --rm ollama-init</code>. Avec Ollama installé directement, exécute <code>ollama pull {models?.generation||'qwen3:8b'}</code> puis <code>ollama pull {models?.embedding||'nomic-embed-text'}</code>. Aucun téléchargement ne sera lancé automatiquement depuis cette page.</p></div>}
  <div className="ai-privacy-note"><ShieldCheck size={18}/><div><strong>Protection du mode local</strong><span>Fournisseur : Ollama · fallback cloud désactivé · aucun texte ni document n’est envoyé à une API distante par le moteur IA de cette version.</span></div></div>
  <div className="ai-benchmark-head"><div><h3>Benchmark réel</h3><p>Envoie une courte consigne de test aux modèles locaux déjà installés. Aucun document personnel n’est utilisé.</p></div><button className="primary-button" onClick={()=>void runBenchmark()} disabled={testing||loading}><Activity size={15}/>{testing?'Mesure en cours…':'Lancer le benchmark'}</button></div>
  {benchmark&&<div className="ai-benchmark-results">
   <div className="ai-benchmark-card"><span>Génération</span><strong>{benchmark.chat?.success?`${benchmark.chat.elapsed_ms} ms`:'Échec / modèle absent'}</strong><small>{benchmark.chat?.tokens_per_second?`${benchmark.chat.tokens_per_second} tokens/s · `:''}{benchmark.chat?.generated_tokens??'—'} tokens</small>{benchmark.chat?.error&&<p>{benchmark.chat.error}</p>}</div>
   <div className="ai-benchmark-card"><span>Embeddings</span><strong>{benchmark.embeddings?.success?`${benchmark.embeddings.elapsed_ms} ms`:'Échec / modèle absent'}</strong><small>{benchmark.embeddings?.dimensions?`${benchmark.embeddings.dimensions} dimensions · ${benchmark.embeddings.items_per_second} éléments/s`:'—'}</small>{benchmark.embeddings?.error&&<p>{benchmark.embeddings.error}</p>}</div>
  </div>}
  {benchmark?.chat?.success&&<div className="ai-benchmark-preview"><strong>Extrait de la réponse du modèle</strong><p>{benchmark.chat.response_preview}</p></div>}
  {resources?.limitations?.length>0&&<div className="ai-limitations"><strong>Limites de mesure</strong><ul>{resources.limitations.map((item:string,index:number)=><li key={index}>{item}</li>)}</ul></div>}
 </section>;
}

function AdminPanel({token,run,flash}:{token:string;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;flash:(msg:string)=>void}) {
 const [users,setUsers]=useState<any[]>([]);const [search,setSearch]=useState('');const [view,setView]=useState<'users'|'logs'>('users');const [summary,setSummary]=useState<any>(null);const [logs,setLogs]=useState<any[]>([]);
 async function load(){const [items,stats]=await Promise.all([api<any[]>('/auth/admin/users',{},token),api<any>('/auth/admin/summary',{},token)]);setUsers(items);setSummary(stats);}
 async function loadLogs(){setLogs(await api<any[]>('/auth/admin/audit-logs?limit=100',{},token));}
 useEffect(()=>{run(load);/* eslint-disable-next-line react-hooks/exhaustive-deps */},[]);
 async function changeRole(id:string,role:string){const result=await run(()=>api<any>(`/auth/admin/users/${id}/role`,{method:'PATCH',body:JSON.stringify({role})},token));if(result){flash('Rôle mis à jour.');await load();}}
 async function toggleActive(item:any){const result=await run(()=>api<any>(`/auth/admin/users/${item.id}/active`,{method:'PATCH',body:JSON.stringify({active:!item.active})},token));if(result){flash(item.active?'Compte désactivé.':'Compte réactivé.');await load();}}
 async function switchView(next:'users'|'logs'){setView(next);if(next==='logs')await run(loadLogs);}
 const visible=users.filter(u=>`${u.full_name} ${u.email}`.toLowerCase().includes(search.toLowerCase()));
 return <section><PanelHeading icon={<ShieldCheck/>} title="Administration SOCRA" subtitle="Vue d'ensemble, gestion des comptes, rôles et journal des opérations."/>
 <div className="admin-summary">{[{label:'Comptes',value:summary?.users_total??'—'},{label:'Actifs',value:summary?.users_active??'—'},{label:'Inactifs',value:summary?.users_inactive??'—'},{label:'Enseignants',value:summary?.roles?.teacher??0}].map(item=><div key={item.label}><span>{item.label}</span><strong>{item.value}</strong></div>)}</div>
 <div className="admin-tabs"><button className={view==='users'?'active':''} onClick={()=>switchView('users')}><Users size={14}/> Comptes</button><button className={view==='logs'?'active':''} onClick={()=>switchView('logs')}><History size={14}/> Journal d'activité</button></div>
 {view==='users'?<><div className="admin-toolbar"><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Rechercher un nom ou un e-mail"/><button className="secondary-button" onClick={()=>run(load)}><RefreshCw size={14}/> Actualiser</button></div><div className="admin-users">{visible.map(item=><div className="admin-user-row" key={item.id}><div className="admin-user-meta"><strong>{item.full_name}</strong><span>{item.email}</span><small>Créé le {new Date(item.created_at).toLocaleDateString('fr-FR')}</small></div><select value={item.role} onChange={e=>changeRole(item.id,e.target.value)}><option value="student">Apprenant</option><option value="teacher">Enseignant</option><option value="admin">Administrateur</option></select><button className={item.active?'secondary-button':'primary-button'} onClick={()=>toggleActive(item)}>{item.active?'Désactiver':'Réactiver'}</button><span className={item.active?'admin-active':'admin-inactive'}>{item.active?'Actif':'Inactif'}</span></div>)}{!visible.length&&<EmptyMessage text="Aucun utilisateur trouvé."/>}</div></>:<div className="admin-audit-list">{logs.map(item=><article className="admin-audit-row" key={item.id}><div><strong>{item.action}</strong><span>{item.actor} · {item.actor_email}</span><small>{item.entity_type} · {item.entity_id}</small></div><time>{new Date(item.created_at).toLocaleString('fr-FR')}</time><pre>{JSON.stringify(item.details,null,2)}</pre></article>)}{!logs.length&&<EmptyMessage text="Aucune opération journalisée pour le moment."/>}</div>}
 <p className="admin-note">Le dernier administrateur actif ne peut pas être rétrogradé ni désactivé. Les modifications de rôle et d'état sont journalisées. L'accès aux statistiques nominatives des apprenants n'est pas donné dans ce journal.</p></section>;
}

function CourseTeamPanel({course,token,run,flash}:{course:Course;token:string;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;flash:(msg:string)=>void}) {
 const [members,setMembers]=useState<any[]>([]);const [email,setEmail]=useState('');const [role,setRole]=useState('editor');
 async function load(){setMembers(await api<any[]>(`/courses/${course.id}/members`,{},token));}
 useEffect(()=>{run(load);/* eslint-disable-next-line react-hooks/exhaustive-deps */},[course.id]);
 async function add(e:FormEvent){e.preventDefault();const result=await run(()=>api<any>(`/courses/${course.id}/members`,{method:'POST',body:JSON.stringify({email,role})},token));if(result){setEmail('');flash('Responsable ajouté au cours.');await load();}}
 async function remove(id:string){const result=await run(()=>api<any>(`/courses/${course.id}/members/${id}`,{method:'DELETE'},token));if(result){flash('Accès du responsable retiré.');await load();}}
 return <div className="course-team-card"><div className="integration-title"><Users size={16}/> Équipe du cours</div><form onSubmit={add} className="course-team-form"><input required type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="E-mail d'un enseignant"/><select value={role} onChange={e=>setRole(e.target.value)}><option value="editor">Éditeur</option><option value="reviewer">Relecteur</option></select><button className="secondary-button">Ajouter</button></form><div className="course-team-members">{members.map(item=><div key={item.id}><span><strong>{item.full_name}</strong><small>{item.email} · {item.role==='editor'?'Éditeur':'Relecteur'}</small></span><button title="Retirer" onClick={()=>remove(item.id)}>×</button></div>)}{!members.length&&<small>Aucun responsable supplémentaire.</small>}</div><small>Seuls les enseignants déjà inscrits peuvent être ajoutés.</small></div>;
}

function MeetingsPanel({course,token,user,canTeach,run,flash}:{course:Course;token:string;user:User;canTeach:boolean;run:<T,>(work:()=>Promise<T>)=>Promise<T|undefined>;flash:(msg:string)=>void}) {const [meetings,setMeetings]=useState<any[]>([]);const [title,setTitle]=useState('Classe virtuelle');const [duration,setDuration]=useState(90);async function load(){setMeetings(await api<any[]>(`/courses/${course.id}/meetings`,{},token));}useEffect(()=>{run(load);/* eslint-disable-next-line react-hooks/exhaustive-deps */},[course.id]);async function create(){const r=await run(()=>api<any>(`/courses/${course.id}/meetings`,{method:'POST',body:JSON.stringify({title,duration})},token));if(r){flash('Salle BigBlueButton créée.');await load();window.open(r.moderator_join_url,'_blank','noopener,noreferrer');}}async function join(id:string){const r=await run(()=>api<any>(`/courses/${course.id}/meetings/${id}/join`,{method:'POST',body:JSON.stringify({full_name:user.full_name,role:'VIEWER'})},token));if(r)window.open(r.join_url,'_blank','noopener,noreferrer');}return <section><PanelHeading icon={<Video/>} title="Classes virtuelles" subtitle="Les salles sont hébergées par un serveur BigBlueButton configuré séparément."/>{canTeach&&<div className="generator-box inline-generator"><label>Nom de la salle<input value={title} onChange={e=>setTitle(e.target.value)}/></label><label>Durée<select value={duration} onChange={e=>setDuration(Number(e.target.value))}><option value={45}>45 min</option><option value={60}>60 min</option><option value={90}>90 min</option><option value={120}>2 heures</option></select></label><button className="primary-button" onClick={create}><Video size={15}/> Créer la salle</button></div>}<div className="tip-box"><strong>Prérequis de connexion</strong><p>BBB_BASE_URL et BBB_SHARED_SECRET doivent être définis côté serveur. Pour activer micro/caméra dans un navigateur, le serveur BBB doit disposer d'un certificat TLS valide.</p></div><div className="meeting-list">{meetings.map(m=><div className="meeting-row" key={m.id}><div className="meeting-icon"><MonitorPlay/></div><div><strong>{m.title}</strong><span>Meeting {m.meeting_id}</span></div><button className="primary-button" onClick={()=>join(m.id)}>Rejoindre</button></div>)}{!meetings.length&&<EmptyMessage text="Aucune salle enregistrée pour ce cours."/>}</div></section>;}

function PanelHeading({icon,title,subtitle}:{icon:any;title:string;subtitle:string}) { return <div className="panel-heading"><div className="panel-heading-icon">{icon}</div><div><h2>{title}</h2><p>{subtitle}</p></div></div>; }
function EmptyMessage({text}:{text:string}) { return <div className="empty-message"><div className="empty-circle"><BookOpen size={19}/></div><p>{text}</p></div>; }

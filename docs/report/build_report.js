const fs=require('fs');const path=require('path');
const D=require('/opt/npm-tools/node_modules/docx');
const {Document,Packer,Paragraph,TextRun,HeadingLevel,Table,TableRow,TableCell,WidthType,ShadingType,ImageRun,AlignmentType,LevelFormat,PageBreak,Footer,PageNumber,TableOfContents,BorderStyle}=D;
const DG='/home/claude/crimesketch_id/docs/diagrams/';
const W=9026;
const F='Calibri';
const p=(t,o={})=>new Paragraph({spacing:{after:120,line:300},...o,children:[new TextRun({text:t,font:F,size:22,...(o.run||{})})]});
const rich=(parts,o={})=>new Paragraph({spacing:{after:120,line:300},...o,children:parts.map(x=>typeof x==='string'?new TextRun({text:x,font:F,size:22}):new TextRun({font:F,size:22,...x}))});
const h1=t=>new Paragraph({heading:HeadingLevel.HEADING_1,children:[new TextRun(t)],pageBreakBefore:true});
const h2=t=>new Paragraph({heading:HeadingLevel.HEADING_2,children:[new TextRun(t)]});
const h3=t=>new Paragraph({heading:HeadingLevel.HEADING_3,children:[new TextRun(t)]});
const bl=t=>new Paragraph({numbering:{reference:'b',level:0},spacing:{after:60,line:290},children:[new TextRun({text:t,font:F,size:22})]});
const bul=a=>a.map(bl);
const bd={style:BorderStyle.SINGLE,size:4,color:'CBD5E1'};const bds={top:bd,bottom:bd,left:bd,right:bd};
function table(head,rows,widths){
  const tot=widths.reduce((a,b)=>a+b,0);const sc=widths.map(w=>Math.round(w*W/tot));sc[sc.length-1]+=W-sc.reduce((a,b)=>a+b,0);
  const cell=(t,i,hd)=>new TableCell({width:{size:sc[i],type:WidthType.DXA},borders:bds,margins:{top:60,bottom:60,left:100,right:100},
    shading:hd?{type:ShadingType.CLEAR,fill:'1E3A5F',color:'auto'}:undefined,
    children:[new Paragraph({children:[new TextRun({text:String(t),font:F,size:19,bold:hd,color:hd?'FFFFFF':'1E293B'})]})]});
  return [new Table({width:{size:W,type:WidthType.DXA},columnWidths:sc,rows:[new TableRow({tableHeader:true,children:head.map((h,i)=>cell(h,i,true))}),...rows.map(r=>new TableRow({cantSplit:true,children:r.map((c,i)=>cell(c,i,false))}))]}),new Paragraph({spacing:{after:160},children:[]})];
}
let figN=0;
function fig(file,caption,maxH=780){
  const buf=fs.readFileSync(DG+file);const w=buf.readUInt32BE(16),h=buf.readUInt32BE(20);
  let tw=600; // scale
   let th=tw*h/w; if(th>maxH){th=maxH;tw=th*w/h;}
  figN++;
  return [new Paragraph({alignment:AlignmentType.CENTER,keepNext:true,spacing:{before:120,after:60},children:[new ImageRun({type:'png',data:buf,transformation:{width:Math.round(tw),height:Math.round(th)},altText:{title:caption,description:caption,name:file}})]}),
   new Paragraph({alignment:AlignmentType.CENTER,spacing:{after:200},children:[new TextRun({text:`Figure ${figN}: ${caption}`,font:F,size:19,italics:true,color:'475569'})]})];
}
const note=t=>new Paragraph({spacing:{before:60,after:160},border:{left:{style:BorderStyle.SINGLE,size:18,color:'B45309',space:8}},indent:{left:200},children:[new TextRun({text:t,font:F,size:21,color:'7C2D12'})]});

const c=[];
// ---- cover
c.push(new Paragraph({spacing:{before:2400,after:200},children:[new TextRun({text:'PROJECT REPORT',font:F,size:24,color:'64748B',bold:true,characterSpacing:80})]}));
c.push(new Paragraph({spacing:{after:120},children:[new TextRun({text:'CrimeSketch-ID',font:F,size:72,bold:true,color:'1E3A5F'})]}));
c.push(new Paragraph({spacing:{after:600},children:[new TextRun({text:'AI-Powered Facial Sketch and Live Face Similarity Matching System',font:F,size:32,color:'334155'})]}));
c.push(p('Technology stack: Django 4.2 · MongoDB (PyMongo) · OpenCV (YOLOv8-face / YuNet / SFace) · Bootstrap 5 · JavaScript',{run:{color:'475569'}}));
c.push(p('Document date: 11 December 2026',{run:{color:'475569'}}));
c.push(new Paragraph({spacing:{before:1600},children:[new TextRun({text:'Important notice. ',font:F,size:21,bold:true}),new TextRun({text:'CrimeSketch-ID produces similarity scores that act as investigative leads. A score is never a probability of identity and is not evidence. Use only lawfully obtained and authorised images.',font:F,size:21})]}));
// ---- toc
c.push(new Paragraph({children:[new PageBreak()]}));
c.push(new Paragraph({spacing:{after:200},children:[new TextRun({text:'Contents',font:F,size:36,bold:true,color:'1E3A5F'})]}));
c.push(new TableOfContents('Contents',{hyperlink:true,headingStyleRange:'1-2'}));


c.push(h1('Abstract'));
c.push(p('CrimeSketch-ID is a web-based decision-support tool that helps an investigator narrow down a list of possible persons of interest from a facial sketch, a photograph or a live camera feed. The user uploads an image or opens the camera; the system finds each face, converts it into a 128-number description (an embedding) using a pretrained face-recognition network, and compares that description with embeddings of reference candidates held in the user’s own workspace. The candidates are returned in ranked order together with a similarity score, the threshold that applies, and the margin by which the top candidate leads the second.'));
c.push(p('The application is implemented in Django 4.2 with MongoDB accessed directly through PyMongo. Face detection uses a fallback chain (optional YOLOv8-face, then YuNet, then Haar cascades); embeddings come from the SFace model through OpenCV, with a clearly labelled HOG fallback. Because sketches score lower than photographs, the system uses a separate sketch threshold and includes an evaluation module that measures genuine and impostor score distributions so that thresholds can be calibrated on real data. Every client has a private workspace, and a single administrator manages client accounts.'));
c.push(p('The project is verified by 233 automated tests. The report records what was measured and what was not: in particular, sketch-matching accuracy on a dataset has not yet been measured, and the sketch threshold is an uncalibrated estimate. A similarity score is an investigative lead; it is not a probability of identity and not evidence.'));
c.push(h2('Keywords'));
c.push(p('Facial sketch matching; face embeddings; SFace; YuNet; YOLOv8-face; cosine similarity; threshold calibration; Django; MongoDB; multi-tenant workspaces.'));

// 1
c.push(h1('1. Introduction'));
c.push(p('Identifying a person from a witness-drawn facial sketch or from a still image is slow when done by manual comparison. CrimeSketch-ID is a web application that accepts a sketch or photograph, detects the face, converts it into a numeric embedding with a pretrained neural network, and ranks stored reference candidates by cosine similarity. A live-camera mode applies the same pipeline continuously to a video stream and can track up to ten faces at once.'));
c.push(p('The system is built on Django with MongoDB as the only data store (no SQL database). Each client works in a private workspace, and a single administrator manages client accounts. This report describes the requirements, design, implementation, testing and deployment of the system as it was actually built, and states plainly what has and has not been measured.'));
c.push(h2('1.1 Scope'));
c.push(...bul(['Sketch and photo search with ranked candidates and side-by-side comparison.','Live webcam analysis (continuous, no capture button), up to 10 faces per frame.','Candidate management with automatic embedding generation.','Search history, analytics (real data only), evaluation and threshold calibration.','Role-based access (one administrator, any number of client accounts) with isolated per-client workspaces.']));

c.push(h2('1.2 Motivation'));
c.push(p('A witness description usually ends as a hand-drawn or software-composed sketch. Sketches differ from photographs in texture, shading and proportion, so a person looking through hundreds or thousands of reference images is slow and tires quickly. Automated comparison cannot replace the investigator’s judgement, but it can reorder a large collection so that the most similar candidates are reviewed first. The motivation for this project is to provide that reordering in a form that is transparent (scores, thresholds and margins are shown), safe by default (no identification claims, private workspaces) and practical (works from a browser, on a laptop or a phone).'));
c.push(h2('1.3 Organisation of this report'));
c.push(p('Sections 2 to 5 define the problem, objectives and proposed system. Sections 6 to 8 describe the architecture, technologies and database. Sections 9 to 14 explain the recognition pipeline step by step. Section 15 documents the implementation (diagrams, access control, routes, security, configuration). Sections 16 and 17 present testing and results, Sections 18 to 20 discuss limitations, risks, future work and conclusions, and the appendices provide setup instructions, a glossary and a diagram index.'));
c.push(h2('1.4 Key terms'));
c.push(...table(['Term','Meaning in this project'],[
['Embedding','A fixed-length vector of numbers produced by a neural network that describes a face; similar faces give vectors pointing in similar directions.'],
['Cosine similarity','The cosine of the angle between two embeddings; 1 means identical direction, 0 unrelated.'],
['Threshold','The minimum cosine value at which the top candidate is labelled a Match instead of Unknown.'],
['Margin','The score lead of the top candidate over the second candidate.'],
['Workspace','The private set of candidates, searches, faces and files owned by one client account.'],
['Genuine / impostor score','Similarity between two images of the same person / of different people; used for calibration.'],
['FMR / FNMR / EER','False match rate, false non-match rate, and the point where they are equal.']],[2,7]));

c.push(h1('2. Problem Statement'));
c.push(p('Investigators often hold only a hand-drawn or composite sketch of a suspect. Searching a reference collection by eye does not scale, and general photo-matching tools are tuned for photographs, where sketches score noticeably lower. The need is a tool that (a) accepts both sketches and photos, (b) returns a ranked shortlist with transparent scores and thresholds, (c) works on live video, and (d) keeps each organisation’s data separate.'));
c.push(h1('3. Objectives'));
c.push(...bul(['Detect faces robustly in photos, pencil sketches and live video using a fallback chain of detectors.','Use a real pretrained embedding model; never random or fabricated vectors or scores.','Rank reference candidates by cosine similarity and label each face Match or Unknown using explicit thresholds.','Give every client a private workspace; allow one administrator to create, deactivate and delete clients.','Report only measured results; calibrate thresholds from real genuine/impostor scores.','Run locally, on a LAN, through a temporary HTTPS tunnel for client demos, or on Render.']));
c.push(h1('4. Existing System'));
c.push(p('Manual comparison of sketches against mugshot books, and general-purpose face-recognition tools that assume photograph-to-photograph input, are the usual approaches. Their limitations are: slow review, no sketch-specific threshold, opaque scoring, and little workspace isolation between teams.'));

c.push(...table(['Approach','Strength','Weakness for this use'],[
['Manual review of mugshot books','Human judgement, no software','Slow, fatigue, does not scale, no audit trail'],
['General photo face-recognition tools','Fast, mature','Tuned for photo-to-photo; no sketch threshold; scores often unexplained'],
['Desktop forensic suites','Feature-rich','Costly, single-machine, limited multi-user separation'],
['Generic cloud face APIs','Easy to integrate','Data leaves the organisation; no control of thresholds or storage']],[3,3,4]));

c.push(h2('Case Study Reference Values'));
c.push(note('The following figures come from a published case study used as background and are NOT results of this implementation: database of 50,000 mugshots, 120 composite sketches, Top-10 accuracy 68%, Top-50 accuracy 85%, average search time 1.8 s.'));
c.push(h1('5. Proposed System'));
c.push(p('The proposed system is a Django web application with a modular recognition pipeline. Upload and live-camera requests pass through preprocessing, detection, embedding and similarity ranking; results, faces and history are stored in MongoDB under the owning client’s identifier.'));
c.push(h2('5.1 Functional requirements'));
c.push(...table(['ID','Requirement'],[
['FR1','Sign in and out; passwords stored only as PBKDF2-SHA256 hashes (310,000 iterations).'],
['FR2','Upload a sketch or photo and receive detected faces with ranked candidates.'],
['FR3','Live camera analysis of up to 10 faces, continuously, showing Match or Unknown per face.'],
['FR4','Side-by-side comparison of the query face with a candidate, with score, threshold and margin.'],
['FR5','Candidate create, read, update, delete and embedding regeneration.'],
['FR6','Search history with stored images and per-face results.'],
['FR7','Analytics and dashboard computed from stored data only.'],
['FR8','Evaluation run with Top-N accuracy and calibration (FMR 1%, 5%, EER); admin can apply suggested thresholds.'],
['FR9','Single administrator creates clients, resets passwords, activates/deactivates and deletes clients (purging or handing over their workspace).'],
['FR10','Each client sees only their own data; the administrator can switch workspace.']],[1,9]));
c.push(h2('5.2 Non-functional requirements'));
c.push(...bul(['Security: CSRF protection, protected media route (sign-in required, own folder only), unlisted hosts rejected, no secrets in the repository.','Honesty: model name stored with each embedding; embeddings of different models are never compared.','Portability: Windows and Linux; Gunicorn or Waitress; environment-driven settings.','Maintainability: automated test suite (233 tests).']));

c.push(h2('5.2.1 Feasibility'));
c.push(...bul(['Technical: every component (Django, PyMongo, OpenCV, ONNX models) is open source and runs on an ordinary laptop CPU; no GPU is required except for the optional YOLO detector.','Operational: the interface is a browser application with a landing page, sign-in and a small set of pages; clients need no installation.','Economic: the software stack has no licence fees except that YOLOv8-face is copyleft and is therefore left off for commercial or demo use; hosting can be a laptop with a tunnel or a small Render service.','Legal and ethical: the use of facial recognition on people is regulated in many places; the system limits access, labels scores as leads, and recommends authorised images only.']));
c.push(h2('5.2.2 Assumptions and constraints'));
c.push(...bul(['Reference candidates are supplied lawfully by the client and are of reasonable quality (frontal, well lit).','Sketches contain a recognisable face; very abstract sketches may not be detected.','Embeddings of different models are never compared, so changing the model requires regenerating candidate embeddings (a Regenerate button exists).','The browser camera requires HTTPS or localhost.','Upload size is limited to 10 MB and file types to jpg, jpeg, png and webp.']));

c.push(h2('5.3 Use case model'));
c.push(...fig('01_use_case.png','Use case diagram'));
c.push(h1('6. System Architecture'));
c.push(p('The system has four layers: presentation (templates and vanilla JavaScript), Django applications, core services (preprocessing, detection, embedding, similarity, workspace scoping) and persistence (MongoDB plus a media folder and model files).'));
c.push(...fig('02_system_architecture.png','Layered system architecture'));
c.push(...fig('20_package_diagram.png','Package diagram'));

c.push(h2('6.0 Module responsibilities'));
c.push(...table(['Module','Responsibility'],[
['config','Settings (environment-driven), URL routing, WSGI entry, protected media route.'],
['core.database','MongoDB connection, collection handles, index creation (ensure_indexes).'],
['core.workspace','Resolves the active workspace and owner filters; access checks.'],
['core.preprocessing','Image loading, size limiting, detector chain, cropping, alignment and normalisation.'],
['core.embeddings','SFace and HOG embedding extraction, model labelling.'],
['core.matching','Cosine and Euclidean metrics, ranking, threshold defaults, match annotation.'],
['core.utils','Helpers, side-by-side comparison data, workspace purge.'],
['accounts','Mongo-backed authentication, middleware, user management, workspace switch, profile, settings.'],
['search','Search service, sketch and live pages, JSON analysis endpoints, comparison view.'],
['candidates','Candidate CRUD and embedding regeneration.'],
['history / analytics','Search history pages and statistics computed from stored data.'],
['evaluation','Evaluation runs, calibration statistics, threshold application.'],
['dashboard','Landing page and signed-in dashboard.']],[3,7]));

c.push(h2('6.1 Deployment'));
c.push(p('Three deployment shapes are supported: local development or LAN (runserver/Waitress); a client demo from a laptop through a Cloudflare quick tunnel with a separate database and media folder; and a Render web service with a persistent disk and MongoDB Atlas.'));
c.push(...fig('03_deployment.png','Deployment diagram'));
c.push(h1('7. Technologies Used'));
c.push(...table(['Area','Technology','Notes'],[
['Web framework','Django 4.2.16','No ORM; DATABASES is empty; custom Mongo authentication.'],
['Database','MongoDB via PyMongo 4.6.3','Collections described in Section 8.'],
['Computer vision','OpenCV 4.9.0.80, NumPy 1.26.4','YuNet and Haar detectors, SFace embeddings (ONNX via OpenCV DNN).'],
['Optional detector','YOLOv8-face (ultralytics, torch)','Optional; copyleft licence (AGPL/GPL) so disabled for commercial or demo deployments.'],
['Serving','Gunicorn 22 (Linux), Waitress 3 (Windows), WhiteNoise 6.7','Static files served by WhiteNoise.'],
['Front end','Bootstrap 5.3, Chart.js, vanilla JS','Black theme with custom CSS tokens.'],
['Testing','Django test runner, mongomock','No live MongoDB needed for tests.'],
['Diagrams','PlantUML','Sources in docs/diagrams.']],[2,3,5]));
c.push(h1('8. Database Design'));
c.push(p('All collections live in the MongoDB database crimesketch_id. Every candidate, search, face and result document carries an owner_id (the client’s user_id). Documents without owner_id are legacy data and belong to the administrator’s default workspace.'));
c.push(...table(['Collection','Purpose and key fields'],[
['users','user_id, username, email, password_hash, role (admin|operator), is_active, last_login'],
['candidates','candidate_id, owner_id, name, age, gender, notes, reference_image_path, embedding[], embedding_model, status'],
['search_history','search_id, owner_id, search_type (SKETCH|IMAGE|WEBCAM), image_path, face_count, processing_time, status'],
['detected_faces','face_doc_id, search_id, bounding_box, embedding[], embedding_model, detector, match_status, match_threshold, margin'],
['search_results','search_id, detected_face_id, candidate_id, similarity_score, distance, rank, is_match'],
['evaluation_runs','run_id, query_kind, top_1/5/10/50 accuracy, average_search_time, calibration'],
['system_settings','key=main; top_k, max_webcam_faces, match_threshold, sketch_threshold']],[2,7]));
c.push(...fig('06_er_collections.png','Entity-relationship diagram of MongoDB collections'));
c.push(...fig('04_class_domain.png','Class diagram of domain documents'));
c.push(h1('9. Methodology'));
c.push(p('Development was iterative. A first version delivered the full pipeline and CRUD; later iterations added the YOLO detector, the landing page and minimalist UI, sketch-specific handling and calibration, a comparison page, single-administrator user management, and per-client workspaces with a black theme. Each iteration was accompanied by automated tests.'));
c.push(...fig('30_activity_search.png','Activity diagram of the search pipeline'));
c.push(h1('10. Image Preprocessing'));
c.push(p('Uploads are validated by extension (jpg, jpeg, png, webp) and size, decoded with OpenCV, and enhanced before detection. Face crops are padded and resized to the encoder’s input size. If no face is found the detector is re-run with more sensitive settings, which is what allows hand-drawn sketches to be processed.'));

c.push(...table(['Step','Operation','Purpose'],[
['1','Load image from upload or frame (OpenCV decode)','Convert any supported format to a BGR array'],
['2','Limit longest side to 1600 px (INTER_AREA)','Bound processing time and memory'],
['3','Detect faces: YOLO, YuNet or Haar (Haar uses histogram equalisation)','Find face boxes; the detector name is stored per face'],
['4','Sensitive retry when no face is found','Lower thresholds help pencil sketches'],
['5','Crop with 15% padding, optional alignment from landmarks','Keep context around the face and reduce rotation'],
['6','Resize to the encoder size; CLAHE contrast (clip 2.0, 8×8 tiles) for the HOG path','Normalise lighting and contrast']],[1,5,4]));

c.push(...fig('31_activity_detector.png','Detector fallback chain'));
c.push(h1('11. Feature Extraction'));
c.push(p('The primary model is SFace, which produces a 128-dimensional embedding (OpenCV DNN, ONNX). If the model file is unavailable, a clearly labelled HOG fallback (1764 dimensions) is used. Every stored embedding carries embedding_model, and comparisons are only made between embeddings of the same model.'));

c.push(h2('11.1 Why a pretrained network'));
c.push(p('Training a face-recognition network needs millions of labelled faces and substantial computing. The project instead uses SFace, a published model distributed through the OpenCV Model Zoo. The embeddings are produced by a real network, never random numbers, which is a strict rule of the project and is enforced by the tests in test_ml.'));
c.push(h2('11.2 Embedding models and tagging'));
c.push(...table(['Model','Dimension','Origin','Status'],[
['SFace','128','OpenCV Zoo ONNX, run with OpenCV DNN','Primary; published cosine threshold 0.363'],
['HOG fallback','1764','Histogram of Oriented Gradients (OpenCV)','Fallback only; labelled and uncalibrated']],[2,1,4,4]));
c.push(p('Each candidate and each detected face stores the name of the model that produced its embedding. The search service only compares embeddings with the same model name, so a mixed database never yields meaningless scores.'));

c.push(h1('12. Similarity Matching'));
c.push(p('The score is max(0, cosine) × 100 and the distance is 1 − cosine. Candidates are ranked and the best is classified using a threshold:'));
c.push(...table(['Model','Photo threshold','Sketch default threshold','Basis'],[
['SFace','0.363','0.29','0.363 is the cosine threshold published with the model; 0.29 is an uncalibrated estimate for sketches.'],
['HOG fallback','0.50','0.40','Uncalibrated.']],[2,2,2,5]));
c.push(p('A margin (lead of the best candidate over the second) is reported alongside. The Evaluation page computes genuine and impostor score distributions and suggests thresholds at FMR 1%, FMR 5% and the equal error rate; the administrator may apply them.'));

c.push(h2('12.1 Formulas'));
c.push(p('For embeddings a and b: cosine(a, b) = (a · b) / (‖a‖ ‖b‖). The reported score is max(0, cosine) × 100 and the distance is 1 − cosine. Euclidean distance is also available as an alternative metric (setting similarity_metric). The margin of the best candidate is score₁ − score₂.'));
c.push(h2('12.2 Worked reading of one real case'));
c.push(p('During testing, one sketch and a photograph of the same person produced a SFace cosine score of 0.359 (35.9%). The photo threshold is 0.363, so that pair fell narrowly below the threshold and would have been labelled Unknown. This single observation is not an accuracy measurement, but it shows why a lower sketch-specific threshold and a calibration tool were added: sketch-to-photo scores are systematically lower than photo-to-photo scores.'));
c.push(h2('12.3 Calibration'));
c.push(p('The Evaluation page builds two lists of scores from the candidate database: genuine scores (images of the same person) and impostor scores (images of different people). From them it computes FMR(t), the share of impostor scores at or above threshold t, and FNMR(t), the share of genuine scores below t. It reports the threshold giving FMR 1%, the threshold giving FMR 5%, and the equal error rate threshold, and the administrator may apply one of them as the sketch or photo threshold. A lower threshold finds more true matches but also more false leads; the choice depends on how costly a false lead is for the client.'));
c.push(note('Calibration is only as good as the data it is run on. It needs several images per person and a representative set of sketches; running it on a handful of images gives unreliable thresholds.'));

c.push(...fig('32_activity_match.png','Match classification'));
c.push(h1('13. Live Camera Module'));
c.push(p('The browser grabs frames at an interval, downscales them, and posts each to the analysis API. The server detects up to ten faces, encodes and ranks them against the client’s candidates, and returns boxes and statuses that the page draws over the video: Match, Unknown face or No face detected. There is no capture button; analysis is continuous. Browsers require HTTPS (or localhost) for camera access, which is why the tunnel or Render is used for remote devices.'));
c.push(...fig('12_seq_live_camera.png','Sequence diagram: live camera'));
c.push(h1('14. Multi-Face Detection'));
c.push(p('The webcam endpoint caps the number of faces at MAX_WEBCAM_FACES (default 10, configurable in settings). Each face is encoded and matched independently, and results are returned with a per-face status.'));
c.push(h1('15. Implementation'));
c.push(h2('15.1 Sequence diagrams'));
c.push(...fig('10_seq_login.png','Sequence: sign in'));
c.push(...fig('11_seq_sketch_search.png','Sequence: sketch or photo search'));
c.push(...fig('13_seq_compare.png','Sequence: side-by-side comparison'));
c.push(...fig('14_seq_admin_client.png','Sequence: administrator creates and deletes a client'));
c.push(...fig('15_seq_workspace_switch.png','Sequence: workspace switch'));
c.push(...fig('16_seq_evaluation.png','Sequence: evaluation and calibration'));
c.push(h2('15.2 Component classes'));
c.push(...fig('05_class_components.png','Class diagram of core components'));
c.push(h2('15.3 Account lifecycle and search status'));
c.push(...fig('40_state_account.png','State diagram: client account'));
c.push(...fig('41_state_search.png','State diagram: search record'));
c.push(h2('15.4 Data flow'));
c.push(...fig('50_dfd_level0.png','Data flow diagram, level 0'));
c.push(...fig('51_dfd_level1.png','Data flow diagram, level 1'));
c.push(h2('15.5 Workspaces and access control'));
c.push(p('core/workspace.py resolves the active workspace for each request: a client’s own user_id, or, for the administrator, the default workspace (including legacy data) or a client chosen with the workspace switch. All queries add an owner filter. Files are stored under kind/owner_id/, and /media/ is served only to signed-in users, restricted to their own folder (administrator: any). Deactivated or deleted accounts lose live sessions at once. Deleting a client either purges their candidates, searches, faces, results and files, or hands them to the administrator.'));
c.push(h2('15.6 URL routes'));
c.push(p('The project exposes 38 URL routes. The main ones:'));
c.push(...table(['Path','Purpose'],[
['/ , /dashboard/','Landing page; dashboard'],
['/login/, /logout/, /profile/, /settings/','Account pages'],
['/users/ (create, toggle, password, delete), /workspace/switch/','Administrator only'],
['/candidates/ (add, edit, delete, regenerate)','Candidate CRUD'],
['/search/sketch/, /search/live/, /search/compare/…','Search pages'],
['/search/api/analyze/sketch/, /search/api/analyze/webcam/','JSON analysis endpoints'],
['/history/, /analytics/, /evaluation/ (run, apply-threshold)','History, analytics, evaluation'],
['/media/…','Protected media']],[5,4]));

c.push(h2('15.6.1 JSON API contract'));
c.push(...table(['Endpoint','Input','Output (summary)'],[
['POST /search/api/analyze/sketch/','Multipart image file, CSRF token','Faces with bounding box, detector, status, ranked candidates with score, distance, margin and threshold; search_id'],
['POST /search/api/analyze/webcam/','One video frame (image), CSRF token','Up to 10 faces with box, status (match, unknown, unmatched), best candidate name and score; optional persistence']],[3,3,5]));
c.push(p('Errors return a JSON message with an HTTP status code (for example 400 for an invalid image; an unauthenticated request is redirected to the sign-in page).'));
c.push(h2('15.8 Security measures'));
c.push(...table(['Concern','Measure'],[
['Passwords','PBKDF2-SHA256, 310,000 iterations, per-user salt; never stored or logged in clear text.'],
['Sessions','HTTP-only, SameSite=Lax cookies, 24-hour lifetime; secure flag when DEBUG is off; deactivated or deleted users lose sessions immediately.'],
['CSRF','Django CSRF middleware on all forms and API posts; trusted origins set for tunnel and Render hostnames.'],
['Hosts','ALLOWED_HOSTS enforced; LAN addresses allowed automatically only in DEBUG.'],
['Media','Served only to signed-in users, restricted to their own folder (administrator: any); anonymous requests receive 401.'],
['Uploads','Extension allow-list, 10 MB limit, decoded by OpenCV before use.'],
['Tenant isolation','Every query filtered by owner_id; cross-client access returns 404.'],
['Secrets','Read from environment variables (.env, excluded from version control).'],
['Privilege','Exactly one administrator; client accounts cannot reach user-management pages.']],[2,7]));
c.push(h2('15.9 Configuration'));
c.push(...table(['Setting (environment)','Effect'],[
['SECRET_KEY, DEBUG','Django secret key and debug mode.'],
['MONGODB_URI, MONGODB_NAME','Database connection and name (demo uses a separate database).'],
['MAX_WEBCAM_FACES','Maximum faces analysed per live frame (default 10).'],
['MEDIA_ROOT','Location of stored images (persistent disk on Render).'],
['SESSION_BACKEND','file (default) or signed_cookies for hosts with ephemeral disks.'],
['BEHIND_PROXY, RENDER_EXTERNAL_HOSTNAME','Trust the tunnel or platform proxy headers and hostname.']],[4,6]));
c.push(h2('15.10 Management commands'));
c.push(...table(['Command','Use'],[
['create_admin','Create the single administrator.'],
['list_users, reset_password','Inspect accounts; reset a forgotten password.'],
['download_models','Download SFace, YuNet (and optionally YOLO) model files.'],
['reset_demo','Reset the demo database and media.']],[3,7]));

c.push(h2('15.7 Code size'));
c.push(...table(['Type','Files','Lines'],[['Python (application)','84','3,824'],['Python (tests)','15','2,287'],['HTML templates','26','948'],['JavaScript','5','316'],['CSS','1','271']],[4,2,2]));
c.push(p('Counts were taken from the repository at the time of the final packaging before this report.',{run:{italics:true,color:'64748B'}}));
c.push(h1('16. Testing'));

c.push(h2('16.0 Test strategy'));
c.push(p('Tests are written with the Django test runner against mongomock, an in-memory imitation of MongoDB, so they run anywhere without a database server. They cover four levels: unit tests of the image, embedding and similarity functions; service tests of search and calibration; view tests through the Django test client, including access control and tenant isolation; and configuration tests that load settings with demo and Render environment variables. The tests generate synthetic images (blank frames and patterns) rather than storing real photographs, so they verify the plumbing, model tagging and ranking logic; they do not measure recognition accuracy.'));

c.push(p('The automated suite contains 233 tests (verified at the last full run, before this documentation-only change; all passed). Tests use mongomock so no database server is required.'));
c.push(...table(['Test module','Tests','Focus'],[
['test_live','48','Live camera, statuses, API behaviour'],
['test_users','37','Admin user management, delete, deactivate'],
['test_workspaces','22','Per-client isolation, purge, media access'],
['test_calibration','16','Genuine/impostor stats, thresholds'],
['test_compare_dashboard','16','Comparison page, dashboard data'],
['test_tunnel','16','Demo/proxy settings, hosts, CSRF origins'],
['test_render','15','Render deployment configuration'],
['test_candidates_search','14','Candidate CRUD and search service'],
['test_ml','14','Detector, encoder, similarity'],
['test_auth','12','Authentication'],
['test_login_recovery','12','Login edge cases'],
['test_theme','8','Black theme assertions'],
['test_pages','3','Page smoke tests'],
['Total','233','']],[3,1,6]));
c.push(p('Additional checks performed: the stylesheet parses cleanly; JavaScript files pass a syntax check; the application was served with Waitress and Gunicorn under demo and Render settings, with login, static files, blocked anonymous media (401) and unlisted-host rejection (400) confirmed.'));
c.push(h2('16.1 Use cases covered'));
c.push(...bul(['Anonymous user cannot read media or protected pages.','A client cannot open another client’s candidates, history or comparison (404).','Deleting a client removes or transfers all of their data.','The second administrator cannot be created.']));
c.push(h1('17. Results'));
c.push(p('This report states only what was measured:'));
c.push(...bul(['All 233 automated tests passed at the last full run.','The pipeline processed a real pencil sketch supplied by the project owner after the sensitive-detection retry was added.','On one sketch/photo pair of the same person the SFace score was 35.9%, just below the 36.3% photo threshold; this motivated the sketch-specific threshold and calibration tooling.']));
c.push(note('No dataset-level accuracy (Top-1/Top-10/Top-50) has been measured for sketches. The sketch threshold of 0.29 is an estimate, not a calibrated value. Run the Evaluation page on a representative, lawfully obtained dataset to obtain real figures before relying on any threshold.'));

c.push(h2('17.1 Discussion'));
c.push(p('The functional behaviour of the system is verified: a face is found or reported absent, embeddings are tagged with their model, candidates are ranked, thresholds decide Match or Unknown, and each client sees only its own data. What remains open is statistical: how well sketches are matched on a real collection. The system is built so that this can be answered without code changes: add candidates with several images each, add sketches, run the evaluation, and read the Top-N accuracy and calibration figures that the module computes from the stored data.'));
c.push(h2('17.2 Recommended acceptance procedure'));
c.push(...bul(['Prepare a lawful test set with at least several people, each with a photo and one or more sketches.','Load the photos as candidates in a test workspace.','Run the evaluation and record Top-1, Top-5 and Top-10 accuracy and the calibration thresholds.','Apply a threshold, repeat with a separate set, and record the false-lead rate.','Only then decide whether the accuracy suits the intended use.']));

c.push(h1('18. Limitations'));
c.push(...bul(['Sketch accuracy has not been measured on a dataset; SFace is trained on photographs and scores sketches lower.','Real YOLOv8-face inference was not exercised in the build environment; YOLO adds a copyleft licence obligation.','The user interface and animations were not viewed in a real browser during the build; phone camera behaviour is untested here.','The Windows batch scripts and the Render deployment were not executed in the build environment.','Similarity is not identification; lighting, pose, age and sketch style all affect scores.','Embeddings are compared exhaustively; very large candidate sets would need an index.','Per-client settings are global; sessions are file-based or signed cookies.','Facial recognition is legally and ethically sensitive; deployment needs authorisation, consent rules and data-protection review.']));

c.push(h2('18.1 Risk register'));
c.push(...table(['Risk','Impact','Mitigation'],[
['False match (wrong person)','Investigator is misled','Scores shown as leads, margin shown, notice on every page; human review required'],
['Missed match','True person not shortlisted','Sketch threshold and calibration; review top-K rather than only matches'],
['Bias of the pretrained model','Unequal accuracy across groups','Evaluate on a representative set; do not rely on scores alone'],
['Data leak between clients','Confidentiality breach','owner_id filter on all queries, protected media, tests'],
['Misuse of images','Privacy and legal harm','Authorised images only; single administrator; client deletion purges data'],
['Licence conflict (YOLO)','Copyleft obligations','YOLO off by default for commercial and demo use']],[3,3,4]));

c.push(h1('19. Future Scope'));
c.push(...bul(['Calibrate and fine-tune on a sketch–photo dataset; consider a sketch-specific embedding model.','Approximate nearest-neighbour index for large databases.','Per-client settings, audit logging, two-factor authentication.','Encrypted storage of images and embeddings; retention policies.','Background processing for batch uploads; reporting exports.']));
c.push(h1('20. Conclusion'));
c.push(p('CrimeSketch-ID delivers a working, tested pipeline from upload or live video to ranked, thresholded similarity leads, with real pretrained models, honest labelling of uncalibrated values, and strict per-client data separation under a single administrator. Its sketch-matching accuracy remains to be measured with the built-in evaluation tools, and the sketch threshold should be calibrated on real data before operational use.'));
c.push(h1('21. User Manual Summary'));
c.push(h3('Administrator'));
c.push(...bul(['Sign in; open Users to create a client (username, email, password), reset a password, activate/deactivate or delete.','Use the workspace switch to view a client’s data; open Evaluation to run calibration and apply thresholds.']));
c.push(h3('Client'));
c.push(...bul(['Add candidates (image + details) – embeddings are generated automatically.','Open Sketch search, upload an image, review ranked candidates and click Compare.','Open Live camera, allow access, and watch Match / Unknown labels update continuously.','Review History and Analytics for past searches.']));
c.push(h1('22. References'));
c.push(...[
'Schroff, F., Kalenichenko, D., Philbin, J. (2015). FaceNet: A Unified Embedding for Face Recognition and Clustering. CVPR.',
'Zhong, Y., Deng, W., Hu, J., Zhao, D., Li, X., Wen, D. (2021). SFace: Sigmoid-Constrained Hypersphere Loss for Robust Face Recognition. IEEE Transactions on Image Processing.',
'Dalal, N., Triggs, B. (2005). Histograms of Oriented Gradients for Human Detection. CVPR.',
'Viola, P., Jones, M. (2001). Rapid Object Detection using a Boosted Cascade of Simple Features. CVPR.',
'Hadsell, R., Chopra, S., LeCun, Y. (2006). Dimensionality Reduction by Learning an Invariant Mapping. CVPR.',
'OpenCV Zoo: YuNet face detector and SFace face recognition models (opencv/opencv_zoo).',
'Django 4.2 documentation; PyMongo 4.6 documentation; MongoDB manual.'].map(bl));


c.push(h1('Appendix A. Setup Guide'));
c.push(p('Requirements: Python 3.12 (newer versions may lack prebuilt wheels for the pinned packages), MongoDB running locally or an Atlas URI.'));
c.push(...table(['Step','Command (from the project folder)'],[
['1. Create environment','python -m venv venv, then activate it'],
['2. Install packages','pip install -r requirements.txt'],
['3. Configure','Copy .env.example to .env and set SECRET_KEY and MONGODB_URI'],
['4. Download models','python manage.py download_models'],
['5. Create administrator','python manage.py create_admin'],
['6. Run','python manage.py runserver (or scripts for LAN, demo tunnel or Render)'],
['7. Test','python manage.py test']],[3,7]));
c.push(h1('Appendix B. Glossary'));
c.push(...table(['Term','Definition'],[
['CLAHE','Contrast-limited adaptive histogram equalisation, used to normalise lighting.'],
['ONNX','Open Neural Network Exchange; portable format of the SFace and YuNet models.'],
['YuNet','Lightweight face detector from the OpenCV Zoo.'],
['Haar cascade','Classical Viola–Jones detector, used as last fallback.'],
['HOG','Histogram of Oriented Gradients, a hand-crafted feature used as labelled fallback.'],
['Tenant','A client account and its private workspace.'],
['WhiteNoise','Middleware that serves static files directly from Django.']],[3,7]));
c.push(h1('Appendix C. Diagram Index'));
c.push(...table(['File','Diagram'],[
['01_use_case','Use case diagram'],['02_system_architecture','Layered architecture'],['03_deployment','Deployment'],['04_class_domain / 05_class_components','Class diagrams'],['06_er_collections','Entity-relationship'],['10–16_seq_*','Sequence diagrams'],['20_package_diagram','Package diagram'],['30–32_activity_*','Activity diagrams'],['40–41_state_*','State diagrams'],['50–51_dfd_*','Data flow diagrams']],[5,5]));

const mk=(n)=>({id:n,name:n,basedOn:'Normal',next:'Normal',quickFormat:true});
const doc=new Document({
 creator:'CrimeSketch-ID',features:{updateFields:true},title:'CrimeSketch-ID Project Report',
 styles:{default:{document:{run:{font:F,size:22}}},paragraphStyles:[
  {...mk('Heading1'),run:{font:F,size:36,bold:true,color:'1E3A5F'},paragraph:{spacing:{before:240,after:160},keepNext:true,outlineLevel:0}},
  {...mk('Heading2'),run:{font:F,size:28,bold:true,color:'2563EB'},paragraph:{spacing:{before:240,after:120},keepNext:true,outlineLevel:1}},
  {...mk('Heading3'),run:{font:F,size:24,bold:true,color:'334155'},paragraph:{spacing:{before:160,after:80},keepNext:true,outlineLevel:2}}]},
 numbering:{config:[{reference:'b',levels:[{level:0,format:LevelFormat.BULLET,text:'•',alignment:AlignmentType.LEFT,style:{paragraph:{indent:{left:540,hanging:270}}}}]}]},
 sections:[{properties:{page:{size:{width:11906,height:16838},margin:{top:1440,bottom:1300,left:1440,right:1440}}},
  footers:{default:new Footer({children:[new Paragraph({alignment:AlignmentType.CENTER,children:[new TextRun({text:'CrimeSketch-ID · Project Report · Page ',font:F,size:18,color:'64748B'}),new TextRun({children:[PageNumber.CURRENT],font:F,size:18,color:'64748B'})]})]})},
  children:c}]});
Packer.toBuffer(doc).then(b=>{fs.writeFileSync('/tmp/rep/CrimeSketch-ID_Project_Report.docx',b);console.log('ok',figN)});

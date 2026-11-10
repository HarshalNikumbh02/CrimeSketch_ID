# CrimeSketch-ID: Test Guide for Our Client

Thank you for testing CrimeSketch-ID. This takes about 20 minutes. You only need a web browser (Chrome or Edge recommended) and, for the live camera test, a webcam.

## Signing in
1. Open the link we sent you (it starts with `https://` and ends with `.trycloudflare.com`).
2. Sign in with the username and password we sent you separately.
3. The link is temporary. If it stops working, ask us for a new one.

## Suggested test steps
1. **Add reference people.** Your workspace starts empty and is **private to you**: nobody else can see your reference people, searches or images. *Candidates → Add Candidate*: upload a clear, front-facing photo (JPG, PNG or WEBP, up to 10 MB). You can edit or delete your own people at any time. Only use images you are authorised to use.
2. **Search with a sketch.** *Sketch Search*, choose **Facial Sketch**, upload a sketch, and click **Analyze Image**.
3. **Open a comparison.** Click any ranked candidate to see the query next to the reference. Try *Overlay*, *Full image*, and the arrow keys to move between candidates.
4. **Try the live camera.** *Live Camera → Start camera*, and allow camera access. Faces are detected continuously. Switch **Match references** off to see detection only.
5. **Look at History and the Dashboard.** Every search is logged.

## How to read the results
- The **similarity score** is a comparison measure. It is **not** the probability that two images show the same person.
- **Potential match** means the best candidate reached the match threshold. **Unknown face** means no candidate did. **No face detected** means the system could not find a face.
- **Lead over #2** shows how far the best candidate is ahead of the next one. A clear lead is more informative than a high score alone.
- Hand-drawn sketches usually score lower against photographs than photographs do. Please judge the **ranking** as well as the score.
- Results are leads for a human reviewer. They are not identifications and not legal evidence.

## Please tell us
- Was the right person ranked first, in the top 3, or not at all? (Roughly how many searches?)
- Anything confusing, slow, or broken (a screenshot helps).
- Which features you would want that are missing.

## Privacy
Please upload only images you are allowed to use. Your data is kept in your own private workspace, separate from other users. When testing ends we delete the whole workspace: reference people, searches and all uploaded images.

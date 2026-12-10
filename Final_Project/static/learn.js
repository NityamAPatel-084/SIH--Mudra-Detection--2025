// --- 1. FIREBASE CONFIGURATION ---
const firebaseConfig = {
  apiKey: "AIzaSyDLDuaWPlQUpgesFxX_Wl-koxV1hmjg3Ys",
  authDomain: "mudrav2.firebaseapp.com",
  projectId: "mudrav2",
  storageBucket: "mudrav2.firebasestorage.app",
  messagingSenderId: "865117348632",
  appId: "1:865117348632:web:d119ee49844225e17cb46d"
};

firebase.initializeApp(firebaseConfig);
const db = firebase.firestore();

// --- 2. GLOBAL VARIABLES ---
const app = document.getElementById('app');
let currentModules = [];
let activeIndex = 0;
const mudraCache = {}; 
let currentCourseData = null;

// NEW: video links loaded from local JSON
let videoLinks = null;

// --- 3. HELPER: GET TITLE SAFELY ---
function getModuleTitle(mod, index) {
    if (!mod) return `Module ${index + 1}`;
    if (typeof mod === 'string') return mod;
    return mod.name || mod.Name || mod.title || mod.Title || mod.moduleName || `Module ${index + 1}`;
}

// --- 4. LOAD VIDEO LINKS FROM JSON ---
async function loadVideoLinks() {
    if (videoLinks) return videoLinks; // already loaded

    try {
        const res = await fetch("/static/videolink.json");
        if (!res.ok) throw new Error("Failed to load videolink.json");
        videoLinks = await res.json();
        console.log("Video links loaded:", videoLinks);
    } catch (err) {
        console.error("Error loading video links JSON:", err);
        videoLinks = {}; // avoid repeated failing fetches
    }
    return videoLinks;
}

// --- 5. BUILD YOUTUBE EMBED URL ---
function buildYouTubeEmbedUrl(url) {
    if (!url) return null;
    url = url.trim();

    // Standard YouTube URL
    if (url.includes("youtube.com/watch")) {
        return url.replace("watch?v=", "embed/");
    }

    // Shorts URL
    if (url.includes("youtube.com/shorts/")) {
        const parts = url.split("youtube.com/shorts/");
        if (parts[1]) {
            const id = parts[1].split(/[?&]/)[0];
            return `https://www.youtube.com/embed/${id}`;
        }
    }

    // Short youtu.be URL
    if (url.includes("youtu.be/")) {
        const parts = url.split("youtu.be/");
        if (parts[1]) {
            const id = parts[1].split(/[?&]/)[0];
            return `https://www.youtube.com/embed/${id}`;
        }
    }

    // Fallback (maybe already embed)
    return url;
}

// --- 6. ROUTER ---
window.addEventListener('DOMContentLoaded', () => {
    const params = new URLSearchParams(window.location.search);
    const rawId = params.get('courseId');

    if (rawId) {
        const courseId = decodeURIComponent(rawId);
        renderLearningPage(courseId);
    } else {
        renderCoursesList();
    }
});

// --- 7. PAGE: COURSES LIST ---
async function renderCoursesList() {
    app.innerHTML = `
        <div class="max-w-6xl mx-auto">
            <h2 class="mb-4 fw-bold text-dark">Available Courses</h2>
            <div class="row g-4" id="courseGrid">Loading...</div>
        </div>`;

    try {
        const snapshot = await db.collection("Courses").get();
        const grid = document.getElementById('courseGrid');
        grid.innerHTML = ""; 

        if (snapshot.empty) {
            grid.innerHTML = `<div class="alert alert-warning">No courses found.</div>`;
            return;
        }

        snapshot.forEach(doc => {
            const data = doc.data();
            const modules = data.Modules || data.modules || [];
            const safeLink = `?courseId=${encodeURIComponent(doc.id)}`;

            grid.innerHTML += `
                <div class="col-md-4 col-sm-6">
                    <div class="card h-100 shadow-sm rounded-4 border-0 course-card">
                        <div class="card-header bg-warning-subtle text-center py-5 border-0">
                             <span style="font-size: 3.5rem">🎓</span>
                        </div>
                        <div class="card-body p-4">
                            <h5 class="card-title fw-bold text-dark">${doc.id}</h5>
                            <p class="text-muted small mb-3">${modules.length} Modules Available</p>
                            <a href="${safeLink}" class="btn btn-orange w-100">Start Learning</a>
                        </div>
                    </div>
                </div>`;
        });
    } catch (error) {
        console.error(error);
        app.innerHTML = `<div class="alert alert-danger">Error: ${error.message}</div>`;
    }
}

// --- 8. PAGE: LEARNING INTERFACE ---
async function renderLearningPage(courseId) {
    try {
        const docRef = await db.collection("Courses").doc(courseId).get();
        
        if (!docRef.exists) {
            app.innerHTML = `<div class="alert alert-danger">Course Not Found</div>`;
            return;
        }

        const data = docRef.data();
        currentCourseData = data;
        currentModules = data.Modules || data.modules || [];

        // HTML Structure (includes Video Tutorial block)
        app.innerHTML = `
            <div class="row h-100 g-4">
                <div class="col-md-3 d-none d-md-block h-100">
                    <div class="bg-white p-3 rounded-4 shadow-sm h-100 d-flex flex-column border">
                        <h5 class="text-orange fw-bold mb-3 px-2">Modules</h5>
                        
                        <div id="moduleList" class="overflow-auto flex-grow-1 mb-3"></div>
                        
                        <div class="pt-3 border-top">
                            <button id="testBtn" class="btn btn-orange w-100 fw-bold shadow-sm">Test</button>
                        </div>
                    </div>
                </div>

                <div class="col-md-9 h-100">
                    <div class="bg-white p-4 rounded-4 shadow-sm h-100 border d-flex flex-column">
                        <div class="d-flex justify-content-between align-items-center mb-4">
                            <div>
                                <h2 id="moduleTitle" class="fw-bold text-dark m-0">Loading...</h2>
                                <span id="moduleCategory" class="badge bg-warning text-dark mt-2">...</span>
                            </div>
                            <button id="startPracticeBtn" class="btn btn-orange px-4 py-2">Start Practice</button>
                        </div>

                        <div class="row">
                            <div class="col-lg-6">
                                <h5 class="text-orange fw-bold mb-2">Description</h5>
                                <p id="moduleDesc" class="text-secondary mb-4 lh-base">...</p>
                                
                                <h5 class="text-orange fw-bold mb-2">Formation</h5>
                                <p id="moduleFormation" class="text-secondary small ps-1 lh-lg">...</p>

                                <!-- VIDEO SECTION -->
                                <div class="mt-4">
                                    <h5 class="text-orange fw-bold mb-2">Video Tutorial</h5>
                                    <div id="videoContainer" 
                                         class="rounded-4 overflow-hidden d-flex align-items-center justify-content-center"
                                         style="background:#f8f9fa; aspect-ratio:16/9; max-width:100%;">
                                        <span class="text-muted small">Video will appear here...</span>
                                    </div>
                                </div>
                            </div>

                            <div class="col-lg-6">
                                <div class="image-display-container">
                                    <img id="img1" class="mudra-img" src="" onerror="this.style.display='none'">
                                    <img id="img2" class="mudra-img" src="" onerror="this.style.display='none'">
                                    <img id="img3" class="mudra-img" src="" onerror="this.style.display='none'">
                                    <img id="img4" class="mudra-img" src="" onerror="this.style.display='none'">
                                </div>
                                <p class="text-center text-muted small mt-2">Reference Images</p>
                            </div>
                        </div>
                    </div>
                </div>
            </div>`;

        renderSidebar();
        
        // TEST BUTTON LOGIC
        document.getElementById('testBtn').addEventListener('click', () => {
            if (currentCourseData && currentCourseData.test && Array.isArray(currentCourseData.test) && currentCourseData.test.length > 0) {
                const testArray = currentCourseData.test;
                const testString = testArray.join(',');
                const testingAppUrl = "http://127.0.0.1:5002/start_test_external"; 
                const fullLink = `${testingAppUrl}?mudras=${encodeURIComponent(testString)}&courseId=${encodeURIComponent(courseId)}`;
                window.open(fullLink, '_blank');
            } else {
                alert("No test data available for this course.");
            }
        });

        await loadModule(0);

    } catch (error) {
        console.error("Render Error:", error);
    }
}

// --- 9. SIDEBAR RENDER ---
function renderSidebar() {
    const list = document.getElementById('moduleList');
    list.innerHTML = '';

    currentModules.forEach((mod, index) => {
        const div = document.createElement('div');
        div.className = `module-item ${index === activeIndex ? 'active' : ''}`;
        const title = getModuleTitle(mod, index);
        div.innerText = `${index + 1}. ${title}`;
        div.onclick = () => loadModule(index);
        list.appendChild(div);
    });
}

// --- 10. LOAD MODULE + VIDEO ---
async function loadModule(index) {
    activeIndex = index;
    renderSidebar(); 

    const mod = currentModules[index];
    const rawTitle = (typeof mod === 'string') ? mod : (mod.name || mod.Title || `Module ${index + 1}`);
    const mudraName = rawTitle.trim();

    document.getElementById('moduleTitle').innerText = mudraName;
    document.getElementById('moduleCategory').innerText = "Loading...";
    document.getElementById('moduleDesc').innerText = "Fetching details...";
    document.getElementById('moduleFormation').innerText = "...";

    const videoContainer = document.getElementById('videoContainer');
    if (videoContainer) {
        videoContainer.innerHTML = `<span class="text-muted small">Loading video...</span>`;
    }

    // ensure JSON is loaded
    await loadVideoLinks();

    try {
        let mudraData = null;
        if (mudraCache[mudraName]) {
            mudraData = mudraCache[mudraName];
        } else {
            const docSnap = await db.collection("Mudra").doc(mudraName).get();
            if (docSnap.exists) {
                mudraData = docSnap.data();
                mudraCache[mudraName] = mudraData;
            }
        }

        if (mudraData) {
            document.getElementById('moduleCategory').innerText = mudraData.category || "General";
            document.getElementById('moduleDesc').innerText = mudraData.description || "No description.";
            document.getElementById('moduleFormation').innerText = mudraData.formation || "-";
        } else {
            document.getElementById('moduleCategory').innerText = "Unknown";
            document.getElementById('moduleDesc').innerText = "Details not found.";
            document.getElementById('moduleFormation').innerText = "-";
        }

        // VIDEO FROM JSON
        if (videoContainer) {
            let rawVideoUrl = null;

            if (videoLinks && videoLinks[mudraName] && videoLinks[mudraName].link) {
                rawVideoUrl = videoLinks[mudraName].link;
            }

            if (rawVideoUrl) {
                const embedUrl = buildYouTubeEmbedUrl(rawVideoUrl);
                console.log("Using video URL for", mudraName, ":", rawVideoUrl, "=>", embedUrl);

                videoContainer.innerHTML = "";
                const iframe = document.createElement("iframe");
                iframe.src = embedUrl;
                iframe.setAttribute("frameborder", "0");
                iframe.setAttribute("allow",
                    "accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                );
                iframe.setAttribute("allowfullscreen", "true");
                iframe.style.width = "100%";
                iframe.style.height = "100%";

                videoContainer.appendChild(iframe);
            } else {
                videoContainer.innerHTML = `<span class="text-muted small">No video available for this mudra.</span>`;
            }
        }

    } catch (error) {
        console.error("Error fetching mudra details:", error);
        if (videoContainer) {
            videoContainer.innerHTML = `<span class="text-danger small">Error loading video.</span>`;
        }
    }

    const imgBase = `static/images/${mudraName}`;
    [1,2,3,4].forEach(i => {
        const img = document.getElementById(`img${i}`);
        if(img) {
            img.src = `${imgBase}/${i}.jpg`;
            img.style.display = 'block';
        }
    });

    const btn = document.getElementById('startPracticeBtn');
    if (btn) {
        const newBtn = btn.cloneNode(true);
        btn.parentNode.replaceChild(newBtn, btn);

        newBtn.onclick = function() {
            const secondAppUrl = "http://127.0.0.1:5001/practice"; 
            const fullLink = `${secondAppUrl}?mudra=${encodeURIComponent(mudraName)}`;
            window.open(fullLink, '_blank');
        };
    }
}
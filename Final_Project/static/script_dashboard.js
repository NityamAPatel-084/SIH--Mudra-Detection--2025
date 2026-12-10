// script_dashboard.js

// 1. Import Firebase SDKs
import { initializeApp } from "https://www.gstatic.com/firebasejs/10.7.1/firebase-app.js";
import { getAuth, onAuthStateChanged, signOut } from "https://www.gstatic.com/firebasejs/10.7.1/firebase-auth.js";
import { getFirestore, doc, getDoc } from "https://www.gstatic.com/firebasejs/10.7.1/firebase-firestore.js";

// 2. Your Firebase Config (SAME as your login file)
const firebaseConfig = {
  apiKey: "AIzaSyDLDuaWPlQUpgesFxX_Wl-koxV1hmjg3Ys",
  authDomain: "mudrav2.firebaseapp.com",
  projectId: "mudrav2",
  storageBucket: "mudrav2.firebasestorage.app",
  messagingSenderId: "865117348632",
  appId: "1:865117348632:web:d119ee49844225e17cb46d"
};

// 3. Initialize
const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
const db = getFirestore(app);

// 4. Select HTML Elements
const profileNameEl = document.getElementById("profile-name");
const profileEmailEl = document.getElementById("profile-email");
const memberDateEl = document.getElementById("member-date");
const welcomeEl = document.getElementById("user-welcome");
const logoutBtn = document.querySelector(".btn-outline"); // Selects the logout button

// 5. Main Logic: Check if user is logged in
onAuthStateChanged(auth, async (user) => {
    if (user) {
        console.log("User detected:", user.uid);
        sessionStorage.setItem("user_uid", user.uid);
        sessionStorage.setItem("user_email", user.email);
        
        // A. Basic Info from Auth (Available immediately)
        profileEmailEl.textContent = user.email;

        // B. Fetch Detailed Info from Firestore
        try {
            const docRef = doc(db, "users", user.uid);
            const docSnap = await getDoc(docRef);

            if (docSnap.exists()) {
                const data = docSnap.data();
                
                // --- UPDATE NAME ---
                const fullName = data.fullName || "Anonymous Dancer";
                profileNameEl.textContent = fullName;
                welcomeEl.textContent = `Welcome, ${fullName.split(' ')[0]}!`; // Shows first name only

                // --- UPDATE DATE ---
                // Firebase stores dates as a "Timestamp" object. 
                // We must check if it exists, then convert it.
                if (data.createdAt) {
                    const dateObj = data.createdAt.toDate(); // Converts Firebase Timestamp to JS Date
                    
                    // Format options: "December 2025"
                    const options = { year: 'numeric', month: 'long' }; 
                    const formattedDate = dateObj.toLocaleDateString('en-US', options);
                    
                    memberDateEl.textContent = `Member since: ${formattedDate}`;
                } else {
                    memberDateEl.textContent = "Member since: Recently";
                }

            } else {
                console.log("No such document!");
            }
        } catch (error) {
            console.error("Error getting document:", error);
        }

    } else {
        // User is NOT logged in. Redirect to login page to prevent unauthorized access.
        console.log("No user found, redirecting...");
        window.location.href = "index.html";
    }
});

// 6. Logout Logic
// 6. Logout Logic
if (logoutBtn) {
    logoutBtn.addEventListener("click", (e) => {
        // ... existing code ...
        signOut(auth).then(() => {
            console.log("User signed out");
            
            // --- CLEAR STORED DATA ---
            sessionStorage.removeItem("user_uid");
            sessionStorage.removeItem("user_email");

            window.location.href = "index.html";
        }).catch((error) => {
            console.error("Error signing out", error);
        });
    });
}
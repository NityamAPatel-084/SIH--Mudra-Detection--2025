// Import the functions you need from the SDKs
import { initializeApp } from "https://www.gstatic.com/firebasejs/9.22.0/firebase-app.js";
import { getFirestore, collection, getDocs } from "https://www.gstatic.com/firebasejs/9.22.0/firebase-firestore.js";

// TODO: Replace the following with your app's Firebase project configuration
const firebaseConfig = {
  apiKey: "AIzaSyDLDuaWPlQUpgesFxX_Wl-koxV1hmjg3Ys",
  authDomain: "mudrav2.firebaseapp.com",
  projectId: "mudrav2",
  storageBucket: "mudrav2.firebasestorage.app",
  messagingSenderId: "865117348632",
  appId: "1:865117348632:web:d119ee49844225e17cb46d"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const db = getFirestore(app);

// DOM Elements
const container = document.getElementById('mudra-container');
const searchInput = document.getElementById('search-input');
const filterSelect = document.getElementById('category-filter');
const modal = document.getElementById('mudra-modal');
const closeBtn = document.querySelector('.close-btn');

// Modal Elements
const modalImg = document.getElementById('modal-img');
const modalTitle = document.getElementById('modal-title');
const modalCategory = document.getElementById('modal-category');
const modalDesc = document.getElementById('modal-desc');
const modalFormation = document.getElementById('modal-formation');

// State to store fetched data
let allMudras = [];

// 1. Fetch Data from Firestore
async function fetchMudras() {
    try {
        const querySnapshot = await getDocs(collection(db, "Mudra"));
        
        allMudras = []; // Reset array
        
        querySnapshot.forEach((doc) => {
            // We use the Document ID as the Name
            const data = doc.data();
            allMudras.push({
                id: doc.id, // e.g., "Chin Mudra"
                category: data.category, // e.g., "single hand"
                description: data.description,
                formation: data.formation
            });
        });

        renderMudras(allMudras);
        
    } catch (error) {
        console.error("Error getting documents: ", error);
        container.innerHTML = "<p>Error loading data. Check console.</p>";
    }
}

// 2. Render Cards
function renderMudras(mudraList) {
    container.innerHTML = ''; // Clear current content

    if (mudraList.length === 0) {
        container.innerHTML = '<p>No Mudras found.</p>';
        return;
    }

    mudraList.forEach(mudra => {
        const card = document.createElement('div');
        card.className = 'card';

        // Construct Image Path: static/images/[Mudra Name]/1.jpg
        const imagePath = `static/images/${mudra.id}/1.jpg`;

        card.innerHTML = `
            <img src="${imagePath}" alt="${mudra.id}" class="card-img" onerror="this.src='https://via.placeholder.com/300?text=No+Image'">
            <div class="card-content">
                <h3 class="card-title">${mudra.id}</h3>
                <span class="card-cat">${mudra.category}</span>
                <button class="btn details-btn">More details</button>
            </div>
        `;

        // Add Click Event for "More details"
        const btn = card.querySelector('.details-btn');
        btn.addEventListener('click', () => openModal(mudra));

        container.appendChild(card);
    });
}

// 3. Search and Filter Logic
// Inside static/js/script.js

function filterData() {
    const searchTerm = searchInput.value.toLowerCase().trim(); // trim removes accidental spaces
    const categoryFilter = filterSelect.value;

    const filtered = allMudras.filter(mudra => {
        // 1. Check if name matches search
        const matchesSearch = mudra.id.toLowerCase().includes(searchTerm);
        
        // 2. Check Category
        // We compare the Firebase data with the HTML dropdown value
        let matchesCategory = false;

        if (categoryFilter === 'all') {
            matchesCategory = true;
        } else {
            // Compare assuming standard string format
            // We use .includes() just in case there is a slight mismatch in text
            matchesCategory = mudra.category.includes(categoryFilter);
            
            // OR use strict comparison (better if data is consistent):
            // matchesCategory = mudra.category === categoryFilter;
        }
        
        return matchesSearch && matchesCategory;
    });

    renderMudras(filtered);
}

// 4. Modal Logic
function openModal(mudra) {
    modalTitle.textContent = mudra.id;
    modalCategory.textContent = mudra.category;
    modalDesc.textContent = mudra.description || "No description available.";
    modalFormation.textContent = mudra.formation || "No formation instructions available.";
    
    // Set Image
    modalImg.src = `static/images/${mudra.id}/1.jpg`;
    
    modal.classList.remove('hidden');
}

// Close Modal
closeBtn.addEventListener('click', () => {
    modal.classList.add('hidden');
});

// Close when clicking outside content
window.addEventListener('click', (e) => {
    if (e.target === modal) {
        modal.classList.add('hidden');
    }
});

// Event Listeners for Search/Filter
searchInput.addEventListener('input', filterData);
filterSelect.addEventListener('change', filterData);

// Initial Load
fetchMudras();
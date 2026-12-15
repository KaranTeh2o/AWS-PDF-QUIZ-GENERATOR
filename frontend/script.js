
const API_URL = "https://2f09ncbo20.execute-api.ap-south-1.amazonaws.com/dev/upload-url";

const pdfFile = document.getElementById("pdfFile");
const uploadArea = document.getElementById("uploadArea");
const fileInfo = document.getElementById("fileInfo");
const uploadButton = document.getElementById("uploadButton");
const statusDiv = document.getElementById("status");

let selectedFile = null;

// Display selected PDF
pdfFile.addEventListener("change", () => {
    const file = pdfFile.files[0];
    handleFile(file);
});

function handleFile(file) {
    if (!file) return;

    if (file.type !== "application/pdf" ||
        !file.name.toLowerCase().endsWith(".pdf")) {
        showStatus("Please select a valid PDF file.", "error");
        return;
    }

    if (file.size > 10 * 1024 * 1024) {
        showStatus("File size must be below 10 MB.", "error");
        return;
    }

    selectedFile = file;

    fileInfo.textContent =
        `Selected: ${file.name} (${(file.size / 1024 / 1024).toFixed(2)} MB)`;

    uploadButton.disabled = false;
    showStatus("", "");
}

// Drag and drop
uploadArea.addEventListener("dragover", (event) => {
    event.preventDefault();
    uploadArea.classList.add("drag-active");
});

uploadArea.addEventListener("dragleave", () => {
    uploadArea.classList.remove("drag-active");
});

uploadArea.addEventListener("drop", (event) => {
    event.preventDefault();
    uploadArea.classList.remove("drag-active");

    const file = event.dataTransfer.files[0];

    if (file) {
        handleFile(file);
        if (selectedFile === file) {
            pdfFile.files = event.dataTransfer.files;
        }
    }
});

// Upload PDF
uploadButton.addEventListener("click", async () => {
    if (!selectedFile) return;

    uploadButton.disabled = true;
    showStatus("Generating secure upload URL...", "info");

    try {
        // Request presigned URL
        const response = await fetch(API_URL, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                filename: selectedFile.name,
                content_type: "application/pdf"
            })
        });

        if (!response.ok) {
            throw new Error("Could not generate upload URL.");
        }

        const data = await response.json();

        showStatus("Uploading PDF to AWS S3...", "info");

        // Upload directly to S3
        const formData = new FormData();

        Object.entries(data.fields).forEach(([key, value]) => {
            formData.append(key, value);
        });

        formData.append("file", selectedFile);

        const uploadResponse = await fetch(data.upload_url, {
            method: "POST",
            body: formData
        });

        if (!uploadResponse.ok) {
            throw new Error("S3 upload failed.");
        }

        showStatus(
            `PDF uploaded successfully!\nQuiz ID: ${data.quiz_id}`,
            "success"
        );

        fileInfo.textContent += "\nS3 Key: " + data.s3_key;

    } catch (error) {
        console.error(error);
        showStatus(error.message, "error");
        uploadButton.disabled = false;
    }
});

function showStatus(message, type) {
    statusDiv.textContent = message;

    const colors = {
        success: "green",
        error: "red",
        info: "#4f46e5"
    };

    statusDiv.style.color = colors[type] || "#64748b";
}

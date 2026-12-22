
const form = document.getElementById("application-form");

const generateButton = document.getElementById("generate");

const statusMessage = document.getElementById("status");

const results = document.getElementById("results");

const cvPreview = document.getElementById("cv-preview");
const letterPreview = document.getElementById("letter-preview");

const cvDownload = document.getElementById("cv-download");
const letterDownload = document.getElementById("letter-download");

const mailPreview = document.getElementById("mail-preview");
const copyMail = document.getElementById("copy-mail");


let cvURL = null;
let letterURL = null;


function createPDF(base64) {

    const binary = atob(base64);

    const bytes = new Uint8Array(binary.length);

    for (let i = 0; i < binary.length; i++) {
        bytes[i] = binary.charCodeAt(i);
    }

    const blob = new Blob(
        [bytes],
        { type: "application/pdf" }
    );

    return URL.createObjectURL(blob);
}


function clearDocuments() {

    if (cvURL !== null) {
        URL.revokeObjectURL(cvURL);
        cvURL = null;
    }

    if (letterURL !== null) {
        URL.revokeObjectURL(letterURL);
        letterURL = null;
    }

    cvPreview.removeAttribute("src");
    letterPreview.removeAttribute("src");

    cvDownload.removeAttribute("href");
    letterDownload.removeAttribute("href");

    mailPreview.value = "";

    results.hidden = true;
}


form.addEventListener("submit", async (event) => {

    event.preventDefault();

    generateButton.disabled = true;

    statusMessage.classList.remove("error");
    statusMessage.classList.add("loading");

    statusMessage.textContent = "Generating application...";

    try {

        const response = await fetch(form.action, {
            method: "POST",
            body: new FormData(form),
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || "Application generation failed"
            );
        }

        clearDocuments();

        cvURL = createPDF(data.cv);
        letterURL = createPDF(data.letter);

        cvPreview.src = cvURL;
        letterPreview.src = letterURL;

        cvDownload.href = cvURL;
        letterDownload.href = letterURL;

        mailPreview.value = data.mail;

        results.hidden = false;

        statusMessage.textContent =
            "Application generated successfully.";

        results.scrollIntoView({
            behavior: "smooth",
        });

    } catch (error) {

        statusMessage.classList.add("error");
        statusMessage.textContent = error.message;

    } finally {

        statusMessage.classList.remove("loading");

        generateButton.disabled = false;

    }

});


copyMail.addEventListener("click", async () => {

    try {

        await navigator.clipboard.writeText(
            mailPreview.value
        );

        copyMail.textContent = "Copied!";

        setTimeout(() => {
            copyMail.textContent = "Copy Email";
        }, 2000);

    } catch {

        copyMail.textContent = "Copy failed";

    }

});



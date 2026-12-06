import { api } from "./shared.js";

let scriptPromise;
export async function initializeNewsEditor(textarea) {
  if (!window.tinymce) {
    if (!scriptPromise)
      scriptPromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = "/static/tinymce/tinymce.min.js";
        script.onload = resolve;
        script.onerror = () => {
          scriptPromise = null;
          reject(new Error("ویرایشگر بارگذاری نشد."));
        };
        document.head.append(script);
      });
    await scriptPromise;
  }
  if (!textarea.isConnected) return;
  await window.tinymce.init({
    target: textarea,
    license_key: "gpl",
    language: "fa",
    directionality: "rtl",
    height: 400,
    menubar: false,
    branding: false,
    promotion: false,
    plugins: "lists link image code",
    toolbar:
      "undo redo | blocks | bold italic underline | bullist numlist | link image | code",
    relative_urls: false,
    remove_script_host: true,
    images_file_types: "jpg,jpeg,png,webp",
    automatic_uploads: true,
    images_upload_handler: async (blobInfo, progress) => {
      const data = new FormData();
      data.set("image", blobInfo.blob(), blobInfo.filename());
      const result = await api("news-inline-images/", { method: "POST", data });
      progress(100);
      return result.location;
    },
    content_style:
      "body { font-family: Tahoma, sans-serif; font-size:14px; line-height:2; color:#284333; } img { max-width:100%;height:auto; }",
  });
}
export async function newsEditorValue(textarea) {
  const editor = window.tinymce?.get(textarea.id);
  if (editor) {
    await editor.uploadImages();
    return editor.getContent();
  }
  return textarea.value;
}

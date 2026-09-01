import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Vepna — AI platforma pro moderní vzdělávání",
    short_name: "Vepna",
    description:
      "Soukromá AI a interaktivní výuka programování pro české školy.",
    start_url: "/",
    display: "standalone",
    background_color: "#f8fbfa",
    theme_color: "#07172f",
    lang: "cs",
    icons: [
      {
        src: "/brand/app-icon-192.png",
        sizes: "192x192",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/brand/app-icon-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "any",
      },
      {
        src: "/brand/app-icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}

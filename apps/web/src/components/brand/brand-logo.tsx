import Image from "next/image";

type BrandLogoProps = {
  className?: string;
  priority?: boolean;
  surface?: "light" | "dark";
  variant?: "wordmark" | "mark";
};

const WORDMARKS = {
  light: {
    src: "/brand/vepna-logo-dark.png",
    width: 900,
    height: 239,
  },
  dark: {
    src: "/brand/vepna-logo-light.png",
    width: 900,
    height: 247,
  },
} as const;

/**
 * Canonical Vepna brand renderer.
 *
 * The current source artwork is raster-only. Keeping every usage behind this
 * component makes a future SVG handoff a single-file replacement.
 */
export function BrandLogo({
  className = "",
  priority = false,
  surface = "light",
  variant = "wordmark",
}: BrandLogoProps) {
  const asset = variant === "mark"
    ? { src: "/brand/vepna-mark.png", width: 444, height: 512 }
    : WORDMARKS[surface];

  return (
    <Image
      src={asset.src}
      width={asset.width}
      height={asset.height}
      alt="Vepna"
      priority={priority}
      sizes={variant === "mark" ? "48px" : "(max-width: 640px) 132px, 156px"}
      className={`block shrink-0 object-contain ${className}`}
    />
  );
}

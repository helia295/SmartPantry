export function buildAllrecipesSearchUrl(title: string): string {
  return `https://www.allrecipes.com/search?q=${encodeURIComponent(title)}`;
}

export function displayRecipeSourceName(sourceName?: string | null): string {
  if (!sourceName || sourceName === "allrecipes-search") return "Allrecipes.com";
  return sourceName;
}

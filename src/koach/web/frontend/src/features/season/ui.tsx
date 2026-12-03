import { useMutation, useQueryClient } from "@tanstack/react-query";

// Each sheet chooses its IDs when it opens, so saving again after a lost
// answer returns what the first save stored (constitution 3.4).

export function useSave<T>(save: () => Promise<T>, onClose: () => void) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: save,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["season"] });
      onClose();
    },
  });
}

export const blankToNull = (value: string) => (value.trim() === "" ? null : value.trim());
export const decimal = (value: string) => value.trim().replace(/,/g, "");

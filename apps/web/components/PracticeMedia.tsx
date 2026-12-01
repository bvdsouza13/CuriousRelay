"use client";
import { PrivateAttachments } from "./JournalPhotos";
export default function PracticeMedia({ practiceId }: { practiceId: string }) {
  return <PrivateAttachments path={`/practice/${practiceId}/media`} practice />;
}

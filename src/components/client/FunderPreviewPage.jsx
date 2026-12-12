import React, { useMemo } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import { csrAPI, withBrandImages } from '../../services/api';
import ClientPortalPage, { asList } from './ClientPortalPage';

// The funder portal as one grant's funder sees it, for staff ("Preview as
// funder", D-018). One call, /csr/projects/<id>/funder-view/, returns what the
// funder's /api/client/ calls would, the year list included; ?project_id=
// opens another year on that list. The server computes it with the same rules,
// so nothing about visibility is decided here. Photos and report files come
// from the staff endpoints, which staff can already read.
//
// The portal asks for one year's branding, data and certificate in the same
// moment; they share one request rather than making three.
export function previewSource(projectId) {
  const pending = new Map();
  const view = (yearId) => {
    const key = yearId || null;
    if (!pending.has(key)) {
      const request = key ? csrAPI.funderView(projectId, key) : csrAPI.funderView(projectId);
      pending.set(key, request);
      const clear = () => { pending.delete(key); };
      request.then(clear, clear);
    }
    return pending.get(key);
  };
  return {
    branding: async (yearId) => withBrandImages((await view(yearId)).branding || null),
    data: async (yearId) => {
      const v = await view(yearId);
      return {
        projects: v.projects ? asList(v.projects) : null,
        project: v.project || null,
        activities: asList(v.activities),
        reports: asList(v.reports),
        deliverables: asList(v.deliverables),
        athletes: asList(v.athletes),
      };
    },
    certificate: async (yearId) => (await view(yearId)).certificate,
    activityPhoto: (activityId, photoId) => csrAPI.activityPhotos.file(activityId, photoId),
    reportFile: (reportId) => csrAPI.reportFile.download(reportId),
  };
}

export default function FunderPreviewPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const source = useMemo(() => previewSource(id), [id]);
  const preview = useMemo(() => ({ onBack: () => navigate(`/csr/${id}`) }), [id, navigate]);
  return <ClientPortalPage source={source} preview={preview} />;
}

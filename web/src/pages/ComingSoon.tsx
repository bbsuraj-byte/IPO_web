import { Button, Card, Stack, Typography } from "@mui/material";
import OpenInNew from "@mui/icons-material/OpenInNew";

/** Pages not migrated yet: they still work in the Streamlit dashboard. */
export default function ComingSoon({ title }: { title: string }) {
  return (
    <Card sx={{ p: 4, maxWidth: 620 }}>
      <Stack spacing={1.5}>
        <Typography variant="h5">{title}</Typography>
        <Typography color="text.secondary">
          This page hasn't moved to the new dashboard yet. It still works in the original Streamlit dashboard
          (start it with <b>run_dashboard.bat</b>).
        </Typography>
        <div>
          <Button variant="contained" endIcon={<OpenInNew />} href="http://localhost:8501" target="_blank">
            Open the Streamlit dashboard
          </Button>
        </div>
      </Stack>
    </Card>
  );
}

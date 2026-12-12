import { useState } from "react"
import { useNavigate } from "react-router"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Spinner } from "@/components/ui/spinner"
import { api } from "@/lib/api"

const TERRAIN = [
  { value: "plain_rolling", label: "Plain or rolling" },
  { value: "mountainous", label: "Mountainous" },
  { value: "steep", label: "Steep" },
]

const LANES = [
  { value: "2", label: "Two-lane" },
  { value: "4", label: "Four-lane" },
  { value: "6", label: "Six-lane" },
]

/** Creates a project. The particulars decide which rules apply. */
export function NewProjectDialog() {
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [name, setName] = useState("")
  const [nh, setNh] = useState("")
  const [consultant, setConsultant] = useState("")
  const [dprDate, setDprDate] = useState("")
  const [terrain, setTerrain] = useState("plain_rolling")
  const [lanes, setLanes] = useState("4")
  const [missing, setMissing] = useState(false)

  async function create(event: React.FormEvent) {
    event.preventDefault()
    if (!name.trim()) {
      setMissing(true)
      return
    }
    setBusy(true)
    try {
      const project = await api.createProject({
        name: name.trim(),
        nh_number: nh.trim(),
        consultant: consultant.trim(),
        dpr_date: dprDate,
        terrain,
        lanes: Number(lanes),
      })
      toast.success("Project created")
      setOpen(false)
      navigate(`/projects/${project.id}`)
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The project was not created")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button variant="outline" />}>New project</DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={create} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>New project</DialogTitle>
            <DialogDescription>Terrain and lanes decide which design rules apply to this DPR.</DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field data-invalid={missing || undefined}>
              <FieldLabel htmlFor="project-name">Project name</FieldLabel>
              <Input
                id="project-name"
                value={name}
                aria-invalid={missing || undefined}
                placeholder="Four-laning of the Sagbara to Netrang section"
                onChange={(event) => {
                  setName(event.target.value)
                  setMissing(false)
                }}
              />
              {missing && <FieldDescription>Give the project a name.</FieldDescription>}
            </Field>
            <Field>
              <FieldLabel htmlFor="project-nh">National Highway number</FieldLabel>
              <Input id="project-nh" value={nh} placeholder="753B" onChange={(event) => setNh(event.target.value)} />
              <FieldDescription>Used to catch text copied from another project's DPR.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="project-consultant">DPR consultant</FieldLabel>
              <Input
                id="project-consultant"
                value={consultant}
                placeholder="Firm that prepared the DPR"
                onChange={(event) => setConsultant(event.target.value)}
              />
              <FieldDescription>Optional. Insights show which checks fail again for the same consultant.</FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="project-dpr-date">Date of the DPR</FieldLabel>
              <Input id="project-dpr-date" type="date" value={dprDate} onChange={(event) => setDprDate(event.target.value)} />
              <FieldDescription>
                Optional. Code rules not yet in force on this date are not applied. Without it, the date on the Main Report cover is used.
              </FieldDescription>
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field>
                <FieldLabel htmlFor="project-terrain">Terrain</FieldLabel>
                <Select items={TERRAIN} value={terrain} onValueChange={(value) => setTerrain(String(value))}>
                  <SelectTrigger id="project-terrain" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {TERRAIN.map((item) => (
                        <SelectItem key={item.value} value={item.value}>
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="project-lanes">Carriageway</FieldLabel>
                <Select items={LANES} value={lanes} onValueChange={(value) => setLanes(String(value))}>
                  <SelectTrigger id="project-lanes" className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {LANES.map((item) => (
                        <SelectItem key={item.value} value={item.value}>
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
            </div>
          </FieldGroup>
          <DialogFooter>
            <Button type="submit" disabled={busy}>
              {busy && <Spinner data-icon="inline-start" />}
              Create project
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

/** Uploads one submission (a revision of the DPR) and starts the review. */
export function UploadDialog({
  projectId,
  nextRevision,
  onUploaded,
}: {
  projectId: string
  nextRevision: number
  onUploaded: () => void
}) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [label, setLabel] = useState("")
  const [missing, setMissing] = useState(false)

  async function upload(event: React.FormEvent) {
    event.preventDefault()
    if (files.length === 0) {
      setMissing(true)
      return
    }
    setBusy(true)
    try {
      await api.upload(projectId, files, label.trim())
      toast.success("Submission uploaded. The review is running.")
      setOpen(false)
      setFiles([])
      setLabel("")
      onUploaded()
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : "The upload failed")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button />}>Upload submission</DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={upload} className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>Upload submission R{nextRevision}</DialogTitle>
            <DialogDescription>
              Add every volume of the DPR. Include the alignment as KML or KMZ to run the ground checks.
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field data-invalid={missing || undefined}>
              <FieldLabel htmlFor="upload-files">Files</FieldLabel>
              <Input
                id="upload-files"
                type="file"
                multiple
                accept=".pdf,.xlsx,.xlsm,.kml,.kmz,.zip,.json"
                aria-invalid={missing || undefined}
                onChange={(event) => {
                  setFiles(Array.from(event.target.files ?? []))
                  setMissing(false)
                }}
              />
              <FieldDescription>
                {missing
                  ? "Choose at least one file."
                  : files.length > 0
                    ? `${files.length} file${files.length === 1 ? "" : "s"} chosen`
                    : "PDF, XLSX, KML, KMZ, or a zip of these."}
              </FieldDescription>
            </Field>
            <Field>
              <FieldLabel htmlFor="upload-label">Label</FieldLabel>
              <Input
                id="upload-label"
                value={label}
                placeholder={`R${nextRevision}: resubmission after observations`}
                onChange={(event) => setLabel(event.target.value)}
              />
            </Field>
          </FieldGroup>
          <DialogFooter>
            <Button type="submit" disabled={busy}>
              {busy && <Spinner data-icon="inline-start" />}
              Upload and review
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

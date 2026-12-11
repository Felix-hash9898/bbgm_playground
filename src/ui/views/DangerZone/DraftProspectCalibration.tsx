import { useState } from "react";
import { logEvent, toWorker } from "../../util/index.ts";

type PreviewResult = Awaited<
	ReturnType<
		typeof import("../../../worker/api/index.ts").default.main.previewDraftProspectCalibration
	>
>;

const DraftProspectCalibration = () => {
	const [busy, setBusy] = useState(false);
	const [preview, setPreview] = useState<PreviewResult | undefined>(undefined);
	const [statusMsg, setStatusMsg] = useState<string | undefined>(undefined);

	const handlePreview = async () => {
		setBusy(true);
		setStatusMsg(undefined);
		try {
			const res = await toWorker("main", "previewDraftProspectCalibration", {
				maxSampleItems: 40,
			});
			setPreview(res);
		} catch (error) {
			setStatusMsg(`Preview failed: ${String(error)}`);
		} finally {
			setBusy(false);
		}
	};

	const handleApply = async () => {
		setBusy(true);
		setStatusMsg(undefined);
		try {
			const res = await toWorker("main", "applyDraftProspectCalibration", {
				maxSampleItems: 40,
			});
			const refreshed = await toWorker(
				"main",
				"previewDraftProspectCalibration",
				{ maxSampleItems: 40 },
			);
			setPreview(refreshed);
			const msg = `Calibrated ${res.updatedCount} undrafted 2018-2025 prospect(s). Skipped: ${res.skippedPids.alreadyCalibrated.length} already calibrated, ${res.skippedPids.locked.length} locked, ${res.skippedPids.manual.length} manually edited.`;
			setStatusMsg(msg);
			logEvent({
				saveToDb: false,
				text: msg,
				type: "info",
			});
		} catch (error) {
			setStatusMsg(`Apply failed: ${String(error)}`);
		} finally {
			setBusy(false);
		}
	};

	const handleRollback = async () => {
		setBusy(true);
		setStatusMsg(undefined);
		try {
			const res = await toWorker(
				"main",
				"rollbackDraftProspectCalibration",
				undefined,
			);
			const refreshed = await toWorker(
				"main",
				"previewDraftProspectCalibration",
				{ maxSampleItems: 40 },
			);
			setPreview(refreshed);
			const msg = `Rolled back ${res.restoredCount} undrafted prospect(s). Skipped: ${res.skippedDraftedPids.length} drafted, ${res.skippedLockedPids.length} locked, ${res.skippedManualPids.length} post-calibration edited, ${res.skippedMismatchedPids.length} mismatched.`;
			setStatusMsg(msg);
			logEvent({
				saveToDb: false,
				text: msg,
				type: "info",
			});
		} catch (error) {
			setStatusMsg(`Rollback failed: ${String(error)}`);
		} finally {
			setBusy(false);
		}
	};

	return (
		<div className="mt-5">
			<h2>2018-2025 Draft Class Calibration</h2>
			<p>
				Preview, apply, or roll back the calibrated 2018-2025 draft prospect
				ratings in place for undrafted real prospects in this save. Existing
				PIDs, ages, histories, and scouting fuzz are preserved, while locked or
				manually customized prospects are skipped.
			</p>
			<div className="d-flex flex-wrap gap-2">
				<button
					type="button"
					className="btn btn-secondary"
					disabled={busy}
					onClick={handlePreview}
				>
					Preview Calibration
				</button>
				<button
					type="button"
					className="btn btn-primary"
					disabled={
						busy || (preview !== undefined && preview.summary.ready === 0)
					}
					onClick={handleApply}
				>
					Apply Calibration
				</button>
				<button
					type="button"
					className="btn btn-warning"
					disabled={
						busy ||
						(preview !== undefined && !preview.summary.hasRollbackBackup)
					}
					onClick={handleRollback}
				>
					Rollback Calibration
				</button>
			</div>

			{statusMsg ? <p className="mt-2 text-info">{statusMsg}</p> : null}

			{preview ? (
				<div className="mt-3 small">
					<p className="mb-1">
						<strong>Version:</strong> {preview.summary.calibrationVersion}{" "}
						(Draft Ratings: {preview.summary.realDraftRatings})
					</p>
					<p className="mb-2">
						<strong>Matched undrafted:</strong>{" "}
						{preview.summary.matchedProspects} | <strong>Ready:</strong>{" "}
						{preview.summary.ready} | <strong>Already calibrated:</strong>{" "}
						{preview.summary.skippedAlreadyCalibrated} |{" "}
						<strong>Locked:</strong> {preview.summary.skippedLocked} |{" "}
						<strong>Manually modified:</strong> {preview.summary.skippedManual}{" "}
						| <strong>Rollback backup entries:</strong>{" "}
						{preview.summary.backupCount}
					</p>
					{preview.items.length > 0 ? (
						<div className="table-responsive" style={{ maxHeight: 240 }}>
							<table className="table table-sm table-striped">
								<thead>
									<tr>
										<th>Year</th>
										<th>Player</th>
										<th>Status</th>
										<th>OVR</th>
									</tr>
								</thead>
								<tbody>
									{preview.items.map((item) => (
										<tr key={item.pid}>
											<td>{item.draftYear}</td>
											<td>{item.name}</td>
											<td>{item.status}</td>
											<td>
												{item.oldOvr} &rarr; {item.newOvr}
											</td>
										</tr>
									))}
								</tbody>
							</table>
						</div>
					) : null}
				</div>
			) : null}
		</div>
	);
};

export default DraftProspectCalibration;
